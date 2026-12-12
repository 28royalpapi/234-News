import {
  boundedRetryDelayMs,
  extractObservationCandidates,
  observationFreshnessWindowMinutes,
  observationRecordIdFromHash,
  buildResearchTimeline, buildVisualCue, canonicaliseUrl, commonsCandidateRelevanceScore, isLikelyArticleCandidate, mapCommonsLicence, parseFeedItems,
  routeResearchDesks,
  scoreForDesk, scoreRelatedStoryTitles, segmentDurations, stripHtml,
  validateGeneratedSegmentNarration,
} from "./worker_core.ts";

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

Deno.test("structured observations capture named Nigerian indicators with units and periods", () => {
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
    "unemployment_rate","external_reserves_usd","exchange_rate_ngn_usd",
    "petrol_pump_price","natural_gas_production","electricity_tariff_ngn_kwh",
  ]) {
    if (!rows.some(row => row.metric_name === metric && row.unit)) {
      throw new Error("Missing structured observation: " + metric + " :: " + JSON.stringify(rows));
    }
  }
  if (observationFreshnessWindowMinutes("exchange_rate_ngn_usd") !== 1440) {
    throw new Error("Exchange-rate freshness window is incorrect");
  }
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

Deno.test("AI rundown narration requires supplied source IDs and stays within the segment word budget", () => {
  const valid = validateGeneratedSegmentNarration({
    narration:"The ministry published a new policy document on Thursday, setting out its proposed implementation timetable.",
    source_article_ids:["article-1"],
    open_questions:["The implementation timetable should be confirmed against the signed circular."],
  },["article-1"],20);
  if (!valid.source_article_ids.includes("article-1")) {
    throw new Error("The accepted narration lost its source citation");
  }
  let rejected = false;
  try {
    validateGeneratedSegmentNarration({
      narration:"The ministry published a new policy document.",
      source_article_ids:["article-not-supplied"],
    },["article-1"],20);
  } catch { rejected = true; }
  if (!rejected) throw new Error("Narration citing an unknown article was accepted");

  rejected = false;
  try {
    validateGeneratedSegmentNarration({
      narration:new Array(80).fill("word").join(" "),
      source_article_ids:["article-1"],
    },["article-1"],20);
  } catch { rejected = true; }
  if (!rejected) throw new Error("Narration exceeding the segment word budget was accepted");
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


Deno.test("unapproved visual assets remain blocked", () => {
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
    throw new Error("Unapproved visual was allowed into a production cue");
  }
  if (cue.continue_presenter_audio !== true || cue.return_to_presenter !== true) {
    throw new Error("Production handoff lost presenter audio or return cue");
  }
  if (cue.event_authenticity !== "illustrative_only_not_event_evidence") {
    throw new Error("Illustrative media was not labelled");
  }
});

Deno.test("rights-cleared illustrative assets may be used only with an illustration label", () => {
  const cue = buildVisualCue({
    id:"asset-2",
    media_type:"image",
    source_url:"https://example.org/chart.png",
    source_page_url:"https://example.org/licence",
    licence_status:"cc_by",
    attribution_requirements:"Credit publisher; CC BY",
    reuse_approved:true,
    illustrative_only:true,
  },2);
  if (cue.production_action !== "eligible_for_producer_review_as_labelled_illustration") {
    throw new Error("Rights-cleared illustration was not clearly labelled for producer review");
  }
  if (cue.event_authenticity !== "illustrative_only_not_event_evidence") {
    throw new Error("Rights clearance was incorrectly treated as event proof");
  }
  if (cue.reuse_approved !== true || cue.illustrative_only !== true) {
    throw new Error("Reuse rights and illustrative status were conflated");
  }
});

Deno.test("event-specific visuals require separate verified-event status before producer review", () => {
  const cue = buildVisualCue({
    id:"asset-3",
    media_type:"image",
    source_url:"https://example.org/event.jpg",
    source_page_url:"https://example.org/source",
    licence_status:"cc_by",
    attribution_requirements:"Credit creator; CC BY",
    reuse_approved:true,
    illustrative_only:false,
  },3);
  if (cue.production_action !== "eligible_for_producer_review_as_event_specific_visual") {
    throw new Error("Event-specific visual was not routed for producer review");
  }
  if (cue.event_authenticity !== "separately_reviewed_event_specific_media") {
    throw new Error("Event-specific status was not labelled separately");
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
