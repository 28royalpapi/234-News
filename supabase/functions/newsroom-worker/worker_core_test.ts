// @deno-types="./xlsx.d.ts"
import * as XLSX from "npm:xlsx@0.18.5";
import { zipSync } from "npm:fflate@0.8.2";
import {
  boundedRetryDelayMs,
  parseNuprcRigDispositionXlsx,
  parseNbsCpiReleasePeriod,
  parseNbsCpiZip,
  canonicalPublisherHost,
  parseCbnNfemFeed,
  parseCbnExchangeRateFeed,
  extractObservationCandidates,
  observationFreshnessWindowMinutes,
  observationFeedPollIntervalMinutes,
  observationRecordIdFromHash,
  missingResearchAssignmentSlugs,
  assertResearchAssignmentsPresent,
  syndicationTextSimilarity,
  buildResearchTimeline, buildVisualCue, canonicaliseUrl, commonsCandidateRelevanceScore, isLikelyArticleCandidate,
  isEligibleStoryLinkArticle, sharesPublisherReportingGroup, mapCommonsLicence, parseFeedItems,
  routeResearchDesks,
  scoreForDesk,
  scoreNewsUrgency,
  newsSourcePriority,
  scoreRelatedStoryTitles,
  minimumStoryCandidateScore, isHeadlineBodyConsistent, segmentDurations, stripHtml,
  truncateCodePoints,
} from "./worker_core.ts";

Deno.test("text truncation preserves a supplementary character at the cutoff", () => {
  const source = "x".repeat(3999) + "📲" + "y";
  const excerpt = truncateCodePoints(source, 4000);
  if (Array.from(excerpt).length !== 4000) {
    throw new Error("Code-point truncation returned the wrong number of characters.");
  }
  if (!excerpt.endsWith("📲")) {
    throw new Error("Code-point truncation split a surrogate pair at the boundary.");
  }
  const lastUnit = excerpt.charCodeAt(excerpt.length - 1);
  if (lastUnit >= 0xD800 && lastUnit <= 0xDBFF) {
    throw new Error("Code-point truncation ended with an unpaired high surrogate.");
  }
});

Deno.test("RSS and Atom items preserve link, title and publication timestamp", () => {
  const rss = `<rss><channel><item><title>CBN releases report</title>
    <link>https://cbn.gov.ng/report?utm_source=rss</link>
    <pubDate>Fri, 11 Dec 2026 07:00:00 GMT</pubDate>
    <description><![CDATA[Official report summary.]]></description></item></channel></rss>`;
  const rows = parseFeedItems(rss, "https://cbn.gov.ng/", 5);
  if (rows.length !== 1 || rows[0].title !== "CBN releases report") throw new Error("RSS item parsing failed");
  if (rows[0].url !== "https://cbn.gov.ng/report?utm_source=rss") throw new Error("RSS link was not preserved");
  if (!rows[0].publishedAt?.includes("2026")) throw new Error("RSS publication date missing");
  const atom = `<feed><entry><title>Grid update</title>
    <link rel="alternate" href="/updates/grid"/>
    <updated>2026-12-11T06:00:00Z</updated><summary>System update</summary></entry></feed>`;
  const atomRows = parseFeedItems(atom, "https://niso.org.ng/", 5);
  if (atomRows[0]?.url !== "https://niso.org.ng/updates/grid") throw new Error("Atom relative link was not resolved");
});

Deno.test("HTML extraction never retains tags or scripts", () => {
  const text = stripHtml("<article>Hello <b>Nigeria</b><script>alert(1)</script> newsroom</article>");
  if (text !== "Hello Nigeria newsroom") throw new Error("HTML cleanup failed");
});

Deno.test("canonical URLs remove tracking parameters but retain source paths", () => {
  const url = canonicaliseUrl("https://publisher.example/story/?utm_source=rss&edition=ng#top");
  if (url !== "https://publisher.example/story?edition=ng") throw new Error(url);
});

Deno.test("desk matching weights headline matches and enforces word boundaries", () => {
  const result = scoreForDesk("Refinery operations resume", "The refinery is operating again.", ["refinery", "gas"]);
  if (result.score !== 33 || result.matched.length !== 1) throw new Error(JSON.stringify(result));
});

Deno.test("rundown durations add up exactly for 15, 30, 60 and custom durations", () => {
  for (const duration of [15, 30, 60, 47, 90, 240]) {
    const segments = segmentDurations(duration);
    if (segments.reduce((sum, value) => sum + value, 0) !== duration) {
      throw new Error(`Duration mismatch for ${duration}`);
    }
  }
});

Deno.test("unknown Commons rights are not auto-cleared", () => {
  if (mapCommonsLicence("", "", "") !== "unknown") throw new Error("Unknown licence was not retained");
  if (mapCommonsLicence("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/", "true") !== "cc_by") {
    throw new Error("CC BY classification failed");
  }
});


Deno.test("homepage discovery rejects institutional navigation but accepts article links", () => {
  if (isLikelyArticleCandidate("Our History | NUPRC", "https://nuprc.gov.ng/history", "https://nuprc.gov.ng/")) {
    throw new Error("History/navigation page should not be treated as a news article");
  }
  if (isLikelyArticleCandidate("NUPRC - Nigerian Upstream Petroleum Regulatory Commission", "https://nuprc.gov.ng/", "https://nuprc.gov.ng/")) {
    throw new Error("Institution homepage should not be treated as an article");
  }
  if (!isLikelyArticleCandidate("2027 Elections: Coalition to Unveil Candidate", "https://www.tvcnews.tv/2027-elections-coalition-to-unveil-candidate/", "https://www.tvcnews.tv/")) {
    throw new Error("Actual publisher story should remain eligible");
  }
  if (!isLikelyArticleCandidate(
    "NUPRC reports 101 rigs in country and 47 active as at October 2026",
    "https://nuprc.gov.ng/media/news/96b4eb9e870064636a6be531",
    "https://nuprc.gov.ng/media/news",
  )) {
    throw new Error("Official NUPRC newsroom article permalink should be eligible for source discovery");
  }
});


Deno.test("story-link candidate input excludes feed summaries, short pages and site navigation", () => {
  const fullText = Array.from({length:60},()=> "independent").join(" ");
  if (!isEligibleStoryLinkArticle(
    "Central Bank publishes monetary policy report",
    "https://publisher.example/central-bank-policy-report",
    fullText,
    false,
  )) throw new Error("A full-text article with a specific permalink should be eligible.");
  if (isEligibleStoryLinkArticle(
    "Central Bank publishes monetary policy report",
    "https://publisher.example/central-bank-policy-report",
    Array.from({length:59},()=> "independent").join(" "),
    false,
  )) throw new Error("A short page should not enter the candidate queue.");
  if (isEligibleStoryLinkArticle(
    "Central Bank publishes monetary policy report",
    "https://publisher.example/central-bank-policy-report",
    fullText,
    true,
  )) throw new Error("A feed summary should not enter the candidate queue.");
  if (isEligibleStoryLinkArticle(
    "Publisher home",
    "https://publisher.example/",
    fullText,
    false,
  )) throw new Error("A publisher homepage should not enter the candidate queue.");
  if (isEligibleStoryLinkArticle(
    "Our History",
    "https://publisher.example/history",
    fullText,
    false,
  )) throw new Error("A navigation page should not enter the candidate queue.");
});

Deno.test("story collaboration groups reports by publisher, source, host and content", () => {
  const base = {
    source_id:"source-a",
    publisher:"The Daily Publisher",
    syndication_group:"url-hash-a",
    content_hash:"text-hash-a",
    original_url:"https://www.publisher.example/story-a",
    canonical_url:"https://publisher.example/story-a",
    original_publisher_url:null,
    feed_summary:false,
  };
  if (!sharesPublisherReportingGroup(base,{...base,source_id:"source-b",original_url:"https://other.example/story"})) {
    throw new Error("A shared registered publisher label must join reports into one group.");
  }
  if (!sharesPublisherReportingGroup(base,{
    ...base,source_id:"source-b",publisher:"Other Outlet",
    syndication_group:"url-hash-b",content_hash:"text-hash-a",
    original_url:"https://other.example/story",
  })) throw new Error("Identical full-text fingerprints must not count as independent.");
  if (!sharesPublisherReportingGroup(base,{
    ...base,source_id:"source-b",publisher:"Other Outlet",
    syndication_group:"url-hash-b",content_hash:"text-hash-b",
    original_url:"https://other.example/story",
    original_publisher_url:"https://publisher.example/original",
  })) throw new Error("Original publisher provenance must join a syndicated copy to its origin.");
  if (sharesPublisherReportingGroup(base,{
    source_id:"source-c",publisher:"Different Outlet",
    syndication_group:"url-hash-c",content_hash:"text-hash-c",
    original_url:"https://independent.example/story",
    canonical_url:"https://independent.example/story",
    original_publisher_url:null,feed_summary:false,
  })) throw new Error("Genuinely separate publisher identities were incorrectly grouped.");
  if (sharesPublisherReportingGroup(base,{...base,feed_summary:true})) {
    throw new Error("Feed summaries must not be counted as independent full-text reporting.");
  }
});

Deno.test("Commons candidates must share a specific story entity or topic", () => {
  const unrelated = commonsCandidateRelevanceScore(
    "Iran schools universities closed energy shortage",
    "State of the Union Address January 2010 Barack Obama",
    "US President Barack Obama delivered an address to Congress.",
  );
  if (unrelated !== 0) throw new Error(`Unrelated visual candidate scored ${unrelated}`);
  const relevant = commonsCandidateRelevanceScore(
    "Dangote Refinery operations and Lagos downstream market",
    "Palm trees beside Dangote Refinery at Leki Village",
    "Palm trees beside Dangote Refinery at Leki Village Lagos Nigeria.",
  );
  if (relevant < 2) throw new Error(`Relevant refinery image scored only ${relevant}`);
});


Deno.test("visual cues keep unapproved or illustrative assets on hold", () => {
  const cue = buildVisualCue({
    id:"asset-1",
    media_type:"video",
    source_url:"https://example.org/clip.mp4",
    source_page_url:"https://commons.wikimedia.org/wiki/File:clip",
    licence_status:"cc_by",
    attribution_requirements:"Credit creator; CC BY 4.0",
    reuse_approved:false,
    illustrative_only:true,
  },1);
  if (cue.production_action !== "hold_pending_editorial_and_rights_review") {
    throw new Error("Unapproved visual was allowed to broadcast");
  }
  if (cue.continue_presenter_audio !== true || cue.return_to_presenter !== true) {
    throw new Error("Production handoff lost presenter audio or return cue");
  }
  if (cue.event_authenticity !== "illustrative_only_not_event_evidence") {
    throw new Error("Illustrative media was not labelled");
  }
});

Deno.test("rights-cleared non-illustrative assets may receive a full-screen cue", () => {
  const cue = buildVisualCue({
    id:"asset-2",
    media_type:"image",
    source_url:"https://example.org/chart.png",
    source_page_url:"https://example.org/licence",
    licence_status:"cc_by",
    attribution_requirements:"Credit publisher; CC BY",
    reuse_approved:true,
    illustrative_only:false,
  },2);
  if (cue.production_action !== "switch_to_full_screen" || cue.reuse_approved !== true) {
    throw new Error("Approved asset did not produce an eligible production cue");
  }
});


Deno.test("Monday 08:00 WAT programme starts its research 24 hours earlier on Sunday", () => {
  const rows = buildResearchTimeline("2026-12-14T07:00:00.000Z",30);
  const advance = rows.find(row=>row.stage==="T_MINUS_24H");
  const liveTen = rows.find(row=>row.stage==="ON_AIR_UPDATE_010");
  const close = rows.find(row=>row.stage==="AFTER_BROADCAST");
  if (advance?.scheduled_at !== "2026-12-13T07:00:00.000Z") throw new Error(JSON.stringify(advance));
  if (liveTen?.scheduled_at !== "2026-12-14T07:10:00.000Z") throw new Error(JSON.stringify(liveTen));
  if (close?.scheduled_at !== "2026-12-14T07:30:00.000Z") throw new Error(JSON.stringify(close));
});

Deno.test("programme-specific routes preserve daily themes and newsroom-wide breaking priorities", () => {
  const monday = routeResearchDesks("daily-sector-watch",true,0);
  const tuesday = routeResearchDesks("daily-sector-watch",true,1);
  const sunday = routeResearchDesks("daily-sector-watch",true,6);
  const breakingProgramme = routeResearchDesks("nigeria-today",false,0);
  if (!monday.includes("energy-oil-gas") || monday.includes("nigerian-politics")) throw new Error("Monday theme route mismatch");
  if (!tuesday.includes("nigerian-politics")) throw new Error("Tuesday theme route mismatch");
  if (sunday.length !== 12) throw new Error("Sunday review should see all desks");
  if (breakingProgramme.length !== 12) throw new Error("General news must see all desks every day");
});


Deno.test("source retrieval retry delay is bounded and honours Retry-After", () => {
  if (boundedRetryDelayMs("0.1", 0) !== 1000) throw new Error("Retry delay fell below minimum");
  if (boundedRetryDelayMs("30", 0) !== 5000) throw new Error("Retry delay exceeded maximum");
  if (boundedRetryDelayMs(null, 0) !== 1000) throw new Error("Default retry delay mismatch");
  if (boundedRetryDelayMs(null, 1) !== 2000) throw new Error("Second retry delay mismatch");
  if (boundedRetryDelayMs(null, 2) !== 0) throw new Error("Unexpected extra retry delay");
});


Deno.test("structured Nigerian macroeconomic and utility observations preserve units and reference periods", () => {
  const economy = extractObservationCandidates(
    "economy",
    "NBS labour force and debt report",
    "The NBS reported an unemployment rate of 5.2% in Q2 2026. The report noted a poverty rate of 31.4% for the same period and public debt of ₦152.4 trillion as at June 2026. Federal government revenue reached ₦25.7 trillion in 2025.",
  );
  const metrics = new Map(economy.map(row => [row.metric_name, row]));
  if (metrics.get("unemployment_rate")?.value_text !== "5.2" ||
      metrics.get("unemployment_rate")?.reference_period !== "Q2 2026") throw new Error(JSON.stringify(economy));
  if (metrics.get("poverty_rate")?.unit !== "%" ||
      metrics.get("public_debt")?.unit !== "NGN trillion" ||
      metrics.get("public_debt")?.value_text !== "152.4" ||
      metrics.get("federal_government_revenue")?.unit !== "NGN trillion") throw new Error(JSON.stringify(economy));

  const energy = extractObservationCandidates(
    "energy",
    "Downstream retail update",
    "The regulator said the petrol pump price was ₦1,045 per litre in November 2026. The agency also discussed refinery operations, consumer access and distribution logistics across the country.",
  );
  if (energy.length !== 1 || energy[0].metric_name !== "petrol_pump_price" ||
      energy[0].unit !== "NGN per litre" || energy[0].value_text !== "1,045" ||
      energy[0].reference_period !== "November 2026") throw new Error(JSON.stringify(energy));

  const power = extractObservationCandidates(
    "electricity",
    "Tariff order",
    "The electricity tariff was ₦225 per kWh under the approved tariff schedule in July 2026. The order also explains customer bands, billing rules and implementation responsibilities.",
  );
  if (power.length !== 1 || power[0].metric_name !== "electricity_tariff_ngn_kwh" ||
      power[0].unit !== "NGN per kWh" || power[0].value_text !== "225") throw new Error(JSON.stringify(power));
});

Deno.test("same headlines with independently written full articles are not automatically syndicated", () => {
  const reportA = "Nigeria central bank announces policy decision after its committee meeting. The governor explained that inflation expectations, credit conditions and financial stability informed the latest decision. Analysts said the announcement could influence investment, borrowing and prices during the coming months.";
  const syndicated = "Nigeria central bank announces policy decision after its committee meeting. The governor explained that inflation expectations, credit conditions and financial stability informed the latest decision. Analysts said the announcement could influence investment, borrowing and prices during the coming months. The statement was released after the official meeting.";
  const independent = "Nigeria central bank announces policy decision after its committee meeting. Officials published a separate notice explaining that the committee reviewed liquidity, reserve levels and recent market movements. The document lists the votes recorded and the effective date for implementation.";
  const nearDuplicateScore = syndicationTextSimilarity(reportA, syndicated);
  const independentScore = syndicationTextSimilarity(reportA, independent);
  if (nearDuplicateScore < 0.65) throw new Error("Near-identical syndication was not grouped: " + nearDuplicateScore);
  if (independentScore >= 0.35) throw new Error("Distinct reporting was incorrectly grouped: " + independentScore);
});

Deno.test("structured observations capture only explicitly labelled full-text metrics", () => {
  const economy = extractObservationCandidates(
    "economy",
    "NBS report",
    "The National Bureau of Statistics said headline inflation stood at 18.6% in October 2026. Food prices rose in some markets. The report contains other figures, including a budget allocation of 500 billion naira.",
  );
  if (economy.length !== 1) throw new Error(JSON.stringify(economy));
  if (economy[0].metric_name !== "headline_inflation" || economy[0].value_text !== "18.6" ||
      economy[0].unit !== "%" || economy[0].reference_period !== "October 2026") {
    throw new Error(JSON.stringify(economy[0]));
  }

  const energy = extractObservationCandidates(
    "energy",
    "NUPRC production update",
    "The commission reported crude oil production of 1.42 million barrels per day in Q3 2026. It also announced an administrative budget of 20 billion naira.",
  );
  if (energy.length !== 1 || energy[0].metric_name !== "crude_oil_production" ||
      energy[0].value_text !== "1.42" || energy[0].unit !== "million barrels per day" ||
      energy[0].reference_period !== "Q3 2026") throw new Error(JSON.stringify(energy));

  const power = extractObservationCandidates(
    "electricity",
    "System report",
    "The NISO report said power generation reached 4,250 MW on the national grid. A separate project cost 30 billion naira.",
  );
  if (power.length !== 1 || power[0].metric_name !== "electricity_generation" ||
      power[0].value_text !== "4,250" || power[0].unit !== "MW") throw new Error(JSON.stringify(power));
});

Deno.test("structured observations capture official Nigerian indicators with units and reference periods", () => {
  const body = [
    "The unemployment rate stood at 5.3 per cent in Q3 2026.",
    "Gross external reserves rose to $42.8 billion in November 2026.",
    "The exchange rate stood at NGN 1,455 per USD on 11 December 2026.",
    "Petrol pump price reached N890 per litre in December 2026.",
    "Natural gas production was 7.2 bscf/d in October 2026.",
    "Electricity tariff was N225.50 per kWh in November 2026.",
  ].join(" ");
  const rows = [
    ...extractObservationCandidates("economy", "Economic data", body),
    ...extractObservationCandidates("finance", "Financial indicators", body),
    ...extractObservationCandidates("energy", "Energy output", body),
    ...extractObservationCandidates("electricity", "Power tariff", body),
  ];
  for (const metric of [
    "unemployment_rate", "external_reserves_usd", "exchange_rate_ngn_usd",
    "petrol_pump_price", "natural_gas_production", "electricity_tariff_ngn_kwh",
  ]) {
    if (!rows.some(row => row.metric_name === metric && row.unit)) {
      throw new Error("Missing structured observation: " + metric + " :: " + JSON.stringify(rows));
    }
  }
  if (observationFreshnessWindowMinutes("exchange_rate_ngn_usd") !== 5760 ||
      observationFreshnessWindowMinutes("cbn_central_rate_ngn_usd") !== 5760 ||
      observationFreshnessWindowMinutes("nfem_close_ngn_usd") !== 5760) {
    throw new Error("CBN business-day exchange rates should allow a normal weekend");
  }
  if (observationFreshnessWindowMinutes("natural_gas_production") !== 1440) {
    throw new Error("Natural gas production should use a daily freshness window");
  }
});

Deno.test("structured observations reject policy promises and projected prices", () => {
  const pledge = "The candidate proposed a maximum petrol price of N200 per litre if elected and pledged to cut fuel costs.";
  const rows = extractObservationCandidates("general", "Campaign promises", pledge + " The proposal was discussed at a public town hall.");
  if (rows.some(row => row.metric_name === "petrol_pump_price")) {
    throw new Error("A campaign promise was incorrectly stored as a current petrol price");
  }
  const forecast = "The government projected headline inflation at 15 per cent next year as part of its economic plan.";
  const projectedRows = extractObservationCandidates("general", "Economic forecast", forecast + " Further policy details were discussed in the same announcement.");
  if (projectedRows.some(row => row.metric_name === "headline_inflation")) {
    throw new Error("A projected inflation target was incorrectly stored as an observed rate");
  }
});

Deno.test("structured observations reject snippets and unrelated numbers", () => {
  const short = extractObservationCandidates("economy", "NBS", "Headline inflation was 18.6%.");
  if (short.length !== 0) throw new Error("Short snippet was treated as a full article");
  const unrelated = extractObservationCandidates(
    "economy",
    "Budget announcement",
    "The government approved a programme with 500 billion naira in funding. Several agencies will participate in the national project.",
  );
  if (unrelated.length !== 0) throw new Error(JSON.stringify(unrelated));
});


Deno.test("NUPRC official rig-count statements become dated source observations", () => {
  const first = extractObservationCandidates(
    "energy",
    "NUPRC reports October 2026 rig activity",
    "As at October 2026, 101 rigs were in country and 47 were active.",
  );
  const total = first.find(row=>row.metric_name==="nuprc_rig_count_total");
  const active = first.find(row=>row.metric_name==="nuprc_rig_count_active");
  if (total?.value_text!=="101" || total.unit!=="rigs" || total.reference_period!=="October 2026") {
    throw new Error("NUPRC total rig count was not extracted with its month and unit: "+JSON.stringify(first));
  }
  if (active?.value_text!=="47" || active.unit!=="rigs" || active.reference_period!=="October 2026") {
    throw new Error("NUPRC active rig count was not extracted with its month and unit: "+JSON.stringify(first));
  }

  const second = extractObservationCandidates(
    "energy",
    "NUPRC rig activity update",
    "The total rig count now stands at 100, out of which 46 are currently active as at October 2026.",
  );
  if (!second.some(row=>row.metric_name==="nuprc_rig_count_total" && row.value_text==="100")) {
    throw new Error("Alternative total rig-count phrasing was not recognised.");
  }
  if (!second.some(row=>row.metric_name==="nuprc_rig_count_active" && row.value_text==="46")) {
    throw new Error("Alternative active rig-count phrasing was not recognised.");
  }
});

Deno.test("NGX market-capitalisation observations preserve currency and scale", () => {
  const rows = extractObservationCandidates(
    "markets",
    "Dangote Refinery Listing Boosts NGX Capitalisation",
    "The shares were listed at ₦525 per share, representing a market capitalisation of approximately ₦65.87 trillion. The listing was completed on the Main Board of Nigerian Exchange Limited.",
  );
  if (rows.length !== 1 || rows[0].metric_name !== "ngx_market_capitalisation" ||
      rows[0].value_text !== "65.87" || rows[0].unit !== "NGN trillion" ||
      rows[0].reference_period !== null) throw new Error(JSON.stringify(rows));
});

Deno.test("observation freshness windows reflect the reporting cadence of each metric", () => {
  if (observationFreshnessWindowMinutes("ngx_all_share_index") !== 60) throw new Error("Market index should have an hourly window");
  if (observationFreshnessWindowMinutes("electricity_generation") !== 60) throw new Error("Grid generation should have an hourly window");
  if (observationFreshnessWindowMinutes("crude_oil_production") !== 1440) throw new Error("Oil production should have a daily window");
  if (observationFreshnessWindowMinutes("headline_inflation") !== 43200) throw new Error("Inflation should have a monthly window");
  if (observationFreshnessWindowMinutes("gdp_growth") !== 129600) throw new Error("GDP should have a quarterly window");
});


Deno.test("observation record identifiers are stable and fit the database UUID column", () => {
  const hash = "3a03de1648e41c3c620bd5ea0aa5e9439751ef0bde8f264fd960101cb4fb998b";
  const first = observationRecordIdFromHash(hash);
  const second = observationRecordIdFromHash(hash);
  if (first !== second || first.length !== 36 ||
      !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(first)) {
    throw new Error("Observation ID is not stable or is not 36 characters: " + first);
  }
  let rejected = false;
  try { observationRecordIdFromHash("abc123"); } catch { rejected = true; }
  if (!rejected) throw new Error("Short hashes must be rejected");
});


Deno.test("full article promotion rejects unrelated headline and body text", () => {
  const mismatch = isHeadlineBodyConsistent(
    "Our journey through YanShan University",
    "The rising cost associated with cultivating, processing and purchasing rice is becoming a significant burden to many Nigerians. Paddy rice production, mill closures and market prices are discussed in detail.",
  );
  const aligned = isHeadlineBodyConsistent(
    "Nigeria rice prices rise as paddy scarcity hurts local mills",
    "The rising cost associated with cultivating and purchasing rice is becoming a significant burden. Rice prices and paddy scarcity have affected local mills.",
  );
  if (mismatch) throw new Error("A mismatched page title was incorrectly accepted as full text");
  if (!aligned) throw new Error("A headline aligned with the extracted article body was rejected");
});

Deno.test("independent story title matching is conservative and rejects broad topic overlap", () => {
  const matching = scoreRelatedStoryTitles(
    "CBN raises monetary policy rate after inflation review",
    "Central Bank of Nigeria raises monetary policy rate following review",
  );
  const unrelated = scoreRelatedStoryTitles(
    "Nigeria launches new national security strategy",
    "Nigeria announces education reform and school funding",
  );
  if (matching < 0.65) throw new Error("A closely related report was not matched: " + matching);
  if (unrelated >= 0.5) throw new Error("Unrelated headlines were linked: " + unrelated);
});


Deno.test("general newsroom articles accept only explicit labelled metrics and use a review-only story threshold", () => {
  const body = [
    "The exchange rate stood at NGN 1,455 per USD on 11 December 2026.",
    "Petrol pump price reached N890 per litre in December 2026.",
    "Gross external reserves rose to $42.8 billion in November 2026.",
    "A crowd gathered in Abuja and officials made several statements.",
  ].join(" ");
  const rows = extractObservationCandidates("general", "Nigeria economic and energy update", body);
  const names = new Set(rows.map(row => row.metric_name));
  for (const name of ["exchange_rate_ngn_usd","petrol_pump_price","external_reserves_usd"]) {
    if (!names.has(name)) throw new Error("General desk missed explicitly labelled metric: "+name);
  }
  if (minimumStoryCandidateScore("general") !== 0.64) {
    throw new Error("General desk story matches must remain candidate-only at the stricter review threshold");
  }
  if (minimumStoryCandidateScore("energy") !== 0.72) {
    throw new Error("Specialist desk story threshold changed unexpectedly");
  }
});


Deno.test("publisher host normalisation removes www and rejects cross-site matches", () => {
  const first = canonicalPublisherHost("https://www.ngxgroup.com/market/report");
  const second = canonicalPublisherHost("https://ngxgroup.com/ngx-download/report");
  const third = canonicalPublisherHost("https://another-publisher.example/report");
  if (first !== "ngxgroup.com" || second !== first) {
    throw new Error("Same publisher host was not normalised consistently");
  }
  if (!third || third === first) throw new Error("Different publisher host was incorrectly merged");
  if (canonicalPublisherHost("javascript:alert(1)") !== "") {
    throw new Error("Non-HTTP source URL was treated as a publisher");
  }
});


Deno.test("CBN NFEM feed preserves dates, weighted average and published high-low-close values", () => {
  const rows = parseCbnNfemFeed([
    {
      id:2513,ratedate:"December-08-2026",weightedAvgRate:"1389.9583",
      highestrate:"1392.5000",lowestrate:"1387.5000",closingrate:"1390.0000",
      simpleAvgRate:"1390.9592",
    },
    {
      id:2514,ratedate:"December-09-2026",weightedAvgRate:"1393.6736",
      highestrate:"1399.0000",lowestrate:"1391.0000",closingrate:"1393.0000",
      simpleAvgRate:"1394.0159",
    },
    {
      id:2515,ratedate:"December-09-2026",weightedAvgRate:"1394.0000",
      highestrate:"1400.0000",lowestrate:"1392.0000",closingrate:"1394.0000",
      simpleAvgRate:"1394.5000",
    },
  ]);
  const weighted = rows.filter(row=>row.metric_name==="exchange_rate_ngn_usd");
  if (weighted.length!==2) throw new Error(JSON.stringify(weighted));
  if (weighted[0].reference_period!=="2026-12-09" || weighted[0].value_text!=="1394") {
    throw new Error("Duplicate source date did not preserve CBN's later correction: "+JSON.stringify(weighted));
  }
  if (weighted[0].unit!=="NGN per USD (NFEM volume-weighted average)") throw new Error("NFEM weighted average unit was lost");
  if (weighted[0].publication_timestamp_precision!=="date") throw new Error("CBN publication date precision was lost");
  if (!rows.some(row=>row.metric_name==="nfem_high_ngn_usd" && row.value_text==="1400")) {
    throw new Error("NFEM high rate was not extracted");
  }
  if (rows.some(row=>row.reference_period==="2026-12-09" && row.value_text==="0")) {
    throw new Error("Zero/placeholder values must not become rate observations");
  }
});

Deno.test("CBN exchange-rate feed selects USD central rates and rejects other currencies", () => {
  const rows=parseCbnExchangeRateFeed([
    {id:1,currency:"US DOLLAR",ratedate:"December-09-2026",centralrate:"1393.0"},
    {id:2,currency:"EURO",ratedate:"December-09-2026",centralrate:"1600.0"},
    {id:3,currency:" US DOLLAR ",ratedate:"December-10-2026",centralrate:"1395.0"},
    {id:4,currency:"US DOLLAR",ratedate:"December-10-2026",centralrate:"1396.0"},
  ]);
  if(rows.length!==2) throw new Error(JSON.stringify(rows));
  if(rows[0].metric_name!=="cbn_central_rate_ngn_usd" || rows[0].value_text!=="1396") {
    throw new Error("CBN USD central rate was not normalized/corrected: "+JSON.stringify(rows));
  }
  if(rows[0].unit!=="NGN per USD (CBN central rate)") throw new Error("Central rate was not distinguished from NFEM");
  if(rows[0].publication_timestamp_precision!=="date") throw new Error("CBN central-rate date precision was lost");
});

Deno.test("CBN structured feed parsers reject unexpected non-array and schema responses", () => {
  for (const parser of [parseCbnNfemFeed,parseCbnExchangeRateFeed]) {
    let rejected=false;
    try { parser({error:"upstream error"}); } catch { rejected=true; }
    if(!rejected) throw new Error("Unexpected CBN payload was accepted");
  }
  let schemaRejected=false;
  try { parseCbnNfemFeed([{ratedate:"December-09-2026",notTheRate:"1"}]); } catch { schemaRejected=true; }
  if(!schemaRejected) throw new Error("Malformed NFEM response was accepted");
});



Deno.test("NBS CPI metadata release titles preserve their source month", () => {
  if (parseNbsCpiReleasePeriod("November 2026 CPI Report") !== "2026-11") {
    throw new Error("November NBS CPI release period was not parsed.");
  }
  for (const invalid of ["2026 November CPI", "October 2026 inflation release", "December 1999 CPI Report"]) {
    if (parseNbsCpiReleasePeriod(invalid) !== null) {
      throw new Error("Invalid NBS CPI report title was accepted: " + invalid);
    }
  }
});

Deno.test("NBS CPI ZIP parser extracts 20 latest national metrics with correct units and source dates", () => {
  const workbook = XLSX.utils.book_new();
  const sheet = XLSX.utils.aoa_to_sheet([
    ["Table 1 Composite Consumer Price Index (Base: 2024 = 100)"],
    [null,null,"All Items Index",null,null,null,null,"All Items less Farm Produce",null,null,null,null,"Food",null,null,null,null,"All Items less Farm Produce and Energy (CORE)"],
    [null,null,"Monthly","12-Month Average","Month-on change (%)","Year-on change (%)","12-Month average change (%)",
      "Monthly","12-Month Average","Month-on change (%)","Year-on change (%)","12-Month average change (%)",
      "Monthly","12-Month Average","Month-on change (%)","Year-on change (%)","12-Month average change (%)",
      "Monthly","12-Month Average","Month-on change (%)","Year-on change (%)","12-Month average change (%)"],
    [null,"Weights",100,null,null,null,null,73.41,null,null,null,null,27.98,null,null,null,null,66.99],
    ["2026","October",147.015205,138.441402,0.432555,14.062537,15.403619,143.601291,137.809337,-0.349920,10.90615,15.111,151.130711,138.74067,-0.7539,19.131886,15.9756,144.410663,138.661236,-0.53315,10.778354,15.670708,46296],
    [null,"November",148.628321,139.954916,1.097244,13.920978,15.124374,146.607505,139.099933,2.093445,11.811392,14.459582,151.311125,140.659097,0.119376,17.944598,16.286583,147.191257,139.924869,1.925477,11.485169,14.923982,46327],
  ]);
  XLSX.utils.book_append_sheet(workbook,sheet,"Table1");
  const workbookBytes = new Uint8Array(XLSX.write(workbook,{type:"array",bookType:"xlsx"}));
  const archiveBytes = zipSync({
    "CPI_NOVEMBER 2026.pdf":new Uint8Array([37,80,68,70]),
    "cpi_1New_November2026.xlsx":workbookBytes,
  });
  const rows = parseNbsCpiZip(archiveBytes,"1446","2026-12-15T00:00:00.000Z");
  if (rows.length !== 20) throw new Error("Expected 20 NBS national metrics: " + rows.length);
  if (rows.some(row=>row.reference_period!=="2026-11" || row.published_at!=="2026-12-15T00:00:00.000Z")) {
    throw new Error("NBS CPI source reporting or publication date was not retained.");
  }
  const headline = rows.find(row=>row.metric_name==="headline_inflation");
  if (!headline || headline.value_text!=="13.920978" || headline.unit!=="%") {
    throw new Error("NBS headline inflation value/unit was not parsed correctly: "+JSON.stringify(headline));
  }
  const allItems = rows.find(row=>row.metric_name==="cpi_all_items_index");
  if (!allItems || allItems.value_text!=="148.628321" || allItems.unit!=="index points (2024=100)") {
    throw new Error("NBS all-items CPI index unit was not parsed correctly: "+JSON.stringify(allItems));
  }
  const food = rows.find(row=>row.metric_name==="food_inflation");
  if (!food || food.value_text!=="17.944598" || food.unit!=="%") {
    throw new Error("NBS food inflation value was not parsed correctly.");
  }
  const core = rows.find(row=>row.metric_name==="core_inflation");
  if (!core || core.value_text!=="11.485169" || core.unit!=="%") {
    throw new Error("NBS core inflation value was not parsed correctly.");
  }
  if (new Set(rows.map(row=>row.source_record_id)).size!==20) {
    throw new Error("NBS CPI source record identifiers are not unique.");
  }
});

Deno.test("NBS CPI ZIP parser rejects invalid dates and unrecognised workbook layouts", () => {
  const workbook = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(workbook,XLSX.utils.aoa_to_sheet([["wrong sheet"]]),"Unknown");
  const workbookBytes = new Uint8Array(XLSX.write(workbook,{type:"array",bookType:"xlsx"}));
  const archiveBytes = zipSync({"cpi_1New_bad.xlsx":workbookBytes});
  let invalidDateRejected=false;
  try { parseNbsCpiZip(archiveBytes,"bad","2026-02-30"); } catch { invalidDateRejected=true; }
  if (!invalidDateRejected) throw new Error("Impossible NBS publication date was accepted.");
  let invalidLayoutRejected=false;
  try { parseNbsCpiZip(archiveBytes,"bad","2026-12-15"); } catch { invalidLayoutRejected=true; }
  if (!invalidLayoutRejected) throw new Error("NBS workbook without Table1 was accepted.");
});

Deno.test("NUPRC rig disposition workbook produces source-dated records only when totals reconcile", () => {
  const workbook = XLSX.utils.book_new();
  const sheet = XLSX.utils.aoa_to_sheet([
    ["Month","Rig Count","","","","","Vessel/Barge Count","",""],
    [null,"Active","Standby","Stacked","Rig Move","Total","Active","Non-Active","Total"],
    [new Date(Date.UTC(2026,0,1)),40,11,8,13,72,7,2,9],
    [new Date(Date.UTC(2026,1,1)),22,25,8,17,72,7,2,9],
    [new Date(Date.UTC(2026,2,1)),31,22,8,12,73,7,2,9],
  ]);
  XLSX.utils.book_append_sheet(workbook,sheet,"Rig Statistics");
  const bytes = new Uint8Array(XLSX.write(workbook,{type:"array",bookType:"xlsx"}));
  const rows = parseNuprcRigDispositionXlsx(
    bytes,"NUPRC-RIG-2026-Q1","2026-04-10T00:00:00.000Z",
  );
  if (rows.length !== 24) throw new Error("Expected 8 metrics for 3 months: "+rows.length);
  if (!rows.some(row=>row.metric_name==="nuprc_rig_count_active" &&
      row.value_text==="40" && row.reference_period==="2026-01")) {
    throw new Error("January active rig count was not extracted.");
  }
  if (!rows.some(row=>row.metric_name==="nuprc_vessel_count_total" &&
      row.value_text==="9" && row.reference_period==="2026-03")) {
    throw new Error("March total vessel count was not extracted.");
  }
  if (rows[0].publication_timestamp_precision!=="date" ||
      rows[0].published_at!=="2026-04-10T00:00:00.000Z") {
    throw new Error("NUPRC publication-date metadata was not preserved.");
  }
  for (const invalidDate of ["not-a-date","2026-02-30T00:00:00.000Z"]) {
    let rejected=false;
    try { parseNuprcRigDispositionXlsx(bytes,"invalid-date",invalidDate); }
    catch { rejected=true; }
    if (!rejected) throw new Error("Invalid NUPRC publication date was accepted: "+invalidDate);
  }
});

Deno.test("failed structured feeds retry hourly while healthy feeds keep their configured interval", () => {
  if (observationFeedPollIntervalMinutes(1440,false) !== 1440) {
    throw new Error("Healthy daily feeds should retain their daily poll interval.");
  }
  if (observationFeedPollIntervalMinutes(1440,true) !== 60) {
    throw new Error("A failed daily feed should retry within one hour.");
  }
  if (observationFeedPollIntervalMinutes(30,true) !== 60) {
    throw new Error("Feed retries must not become more frequent than hourly.");
  }
});

Deno.test("NUPRC parser converts Excel serial month cells from the official workbook", () => {
  const workbook = XLSX.utils.book_new();
  const sheet = XLSX.utils.aoa_to_sheet([
    ["Month","Rig Count","","","","","Vessel/Barge Count","",""],
    [null,"Active","Standby","Stacked","Rig Move","Total","Active","Non-Active","Total"],
    [46023,40,11,8,13,72,7,2,9],
    [46054,22,25,8,17,72,7,2,9],
    [46082,31,22,8,12,73,7,2,9],
  ]);
  XLSX.utils.book_append_sheet(workbook,sheet,"Sheet1");
  const bytes = new Uint8Array(XLSX.write(workbook,{type:"array",bookType:"xlsx"}));
  const rows = parseNuprcRigDispositionXlsx(bytes,"NUPRC-SERIAL-DATES","2026-04-10");
  if (rows.length !== 24) throw new Error("Expected 24 serial-date metrics: "+rows.length);
  for (const period of ["2026-01","2026-02","2026-03"]) {
    if (!rows.some(row=>row.reference_period===period)) {
      throw new Error("Excel serial month was not normalised: "+period);
    }
  }
});

Deno.test("NUPRC rig disposition parser accepts source month labels without dropping the first row", () => {
  const workbook = XLSX.utils.book_new();
  const sheet = XLSX.utils.aoa_to_sheet([
    ["","Rig Count","","","","","Vessel/Barge Count","",""],
    ["Month","Active","Standby","Stacked","Rig Move","Total","Active","Non-Active","Total"],
    ["Jan-26",40,11,8,13,72,7,2,9],
    ["Feb-26",22,25,8,17,72,7,2,9],
  ]);
  XLSX.utils.book_append_sheet(workbook,sheet,"Rig Statistics");
  const bytes = new Uint8Array(XLSX.write(workbook,{type:"array",bookType:"xlsx"}));
  const rows = parseNuprcRigDispositionXlsx(bytes,"NUPRC-RIG-TEXT-MONTHS","2026-04-10T00:00:00.000Z");
  if (rows.length !== 16) throw new Error("Expected both months to be parsed: "+rows.length);
  if (!rows.some(row=>row.metric_name==="nuprc_rig_count_active" && row.value_text==="40" && row.reference_period==="2026-01")) {
    throw new Error("The first month was skipped or mislabelled.");
  }
  if (!rows.some(row=>row.metric_name==="nuprc_vessel_count_total" && row.value_text==="9" && row.reference_period==="2026-02")) {
    throw new Error("The second month was not parsed.");
  }
});

Deno.test("NUPRC rig disposition parser rejects bad totals and unknown layouts", () => {
  const workbook = XLSX.utils.book_new();
  const validHeader = [
    ["","Rig Count","","","","","Vessel/Barge Count","",""],
    ["Month","Active","Standby","Stacked","Rig Move","Total","Active","Non-Active","Total"],
  ];
  const bad = XLSX.utils.aoa_to_sheet([
    ...validHeader,
    [new Date(Date.UTC(2026,0,1)),40,11,8,13,99,7,2,9],
  ]);
  XLSX.utils.book_append_sheet(workbook,bad,"Bad Rig Stats");
  const bytes = new Uint8Array(XLSX.write(workbook,{type:"array",bookType:"xlsx"}));
  let totalsRejected=false;
  try { parseNuprcRigDispositionXlsx(bytes,"bad-total","2026-04-10T00:00:00.000Z"); }
  catch { totalsRejected=true; }
  if(!totalsRejected) throw new Error("Workbook with inconsistent rig totals was accepted.");

  const invalidBook = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(invalidBook,XLSX.utils.aoa_to_sheet([["Report","Data"],["January",40]]),"Unknown");
  const invalidBytes = new Uint8Array(XLSX.write(invalidBook,{type:"array",bookType:"xlsx"}));
  let layoutRejected=false;
  try { parseNuprcRigDispositionXlsx(invalidBytes,"bad-layout","2026-04-10T00:00:00.000Z"); }
  catch { layoutRejected=true; }
  if(!layoutRejected) throw new Error("Unknown workbook layout was accepted.");
});


Deno.test("programme scheduling creates every missing research desk once", () => {
  const missing = missingResearchAssignmentSlugs(
    "occurrence-a",
    ["politics", "economy", "sports", "politics"],
    [
      { occurrence_id: "occurrence-a", desk_slug: "politics" },
      { occurrence_id: "occurrence-b", desk_slug: "economy" },
    ],
  );
  if (JSON.stringify(missing) !== JSON.stringify(["economy", "sports"])) {
    throw new Error("Incorrect missing desk assignment plan: " + JSON.stringify(missing));
  }
  const complete = missingResearchAssignmentSlugs(
    "occurrence-a",
    ["politics", "economy"],
    [
      { occurrence_id: "occurrence-a", desk_slug: "politics" },
      { occurrence_id: "occurrence-a", desk_slug: "economy" },
    ],
  );
  if (complete.length) throw new Error("Existing desk assignments were duplicated");
});

Deno.test("scheduled research cannot complete without desk assignments", () => {
  const researchStages = [
    "T_MINUS_24H",
    "T_MINUS_6H",
    "T_MINUS_2H",
    "T_MINUS_30M",
    "ON_AIR",
    "ON_AIR_UPDATE_010",
    "BREAKING_NEWS_OVERRIDE",
  ];
  for (const stage of researchStages) {
    let blocked = false;
    try {
      assertResearchAssignmentsPresent(stage, []);
    } catch (error) {
      blocked = String(error).includes("has no desk assignments");
    }
    if (!blocked) throw new Error(stage + " was allowed to complete with no assignments");
  }
  assertResearchAssignmentsPresent("T_MINUS_24H", [
    { desk_slug: "nigerian-politics" },
  ]);
  assertResearchAssignmentsPresent("AFTER_BROADCAST", []);
});

Deno.test("national-security leads receive urgent research priority without being verified", () => {
  const kidnapping = scoreNewsUrgency("Gunmen kidnap schoolchildren in northern Nigeria");
  const attack = scoreNewsUrgency("Boko Haram attack reported in Borno");
  const routine = scoreNewsUrgency("Technology company launches a new product");
  if (kidnapping.score !== 100 || kidnapping.tier !== "critical") {
    throw new Error("Kidnapping did not receive the highest alert score.");
  }
  if (attack.tier !== "critical") throw new Error("Terrorism/attack priority was not critical.");
  if (routine.score >= 70) throw new Error("Routine technology news was incorrectly promoted.");
  if (/verified|approved|publish/i.test(kidnapping.reason)) {
    throw new Error("Urgency scoring must not claim verification or approval.");
  }
});

Deno.test("emergency, violent unrest and public-safety incidents outrank routine programme topics", () => {
  const flood = scoreNewsUrgency("State declares emergency after major flood");
  const unrest = scoreNewsUrgency("Violent unrest leads to curfew");
  const collapse = scoreNewsUrgency("Building collapse causes multiple casualties");
  if (flood.score < 85 || unrest.score < 75 || collapse.score < 90) {
    throw new Error("Public-safety urgency scoring is too low.");
  }
});

Deno.test("news radar prefers Nigerian publishers, then global news outlets and reference sources", () => {
  const local = newsSourcePriority("news_publisher","secondary","https://tvcnews.tv/");
  const global = newsSourcePriority("news_publisher","secondary","https://www.bbc.com/news");
  const regulator = newsSourcePriority("regulator","primary","https://www.cbn.gov.ng/");
  if (!(local < global && global < regulator)) {
    throw new Error("Source priority does not reflect Nigeria-first live news coverage.");
  }
});
