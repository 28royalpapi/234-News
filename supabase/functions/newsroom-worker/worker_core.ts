// @deno-types="./xlsx.d.ts"
import * as XLSX from "npm:xlsx@0.18.5";
import { unzipSync } from "npm:fflate@0.8.2";

export function truncateCodePoints(value: string, maxCodePoints: number): string {
  const limit = Math.max(0, Math.floor(maxCodePoints));
  return Array.from(value || "").slice(0, limit).join("");
}

export type FeedCandidate = {
  title: string;
  url: string;
  summary: string;
  publishedAt: string | null;
};

export function decodeEntities(value: string): string {
  return (value || "")
    .replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1")
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&#(\d+);/g, (_m, n) => String.fromCodePoint(Number(n)))
    .replace(/&#x([0-9a-f]+);/gi, (_m, n) => String.fromCodePoint(parseInt(n, 16)));
}

export function stripHtml(value: string): string {
  return decodeEntities((value || "")
    .replace(/<script\b[\s\S]*?<\/script>/gi, " ")
    .replace(/<style\b[\s\S]*?<\/style>/gi, " ")
    .replace(/<[^>]+>/g, " "))
    .replace(/[\u00a0\s]+/g, " ")
    .trim();
}

function tagValue(block: string, names: string[]): string {
  for (const name of names) {
    const expression = new RegExp(
      `<(?:[\\w-]+:)?${name}\\b[^>]*>([\\s\\S]*?)<\\/(?:[\\w-]+:)?${name}\\s*>`,
      "i",
    );
    const match = block.match(expression);
    if (match?.[1]) return match[1].trim();
  }
  return "";
}

function atomHref(block: string): string {
  const links = block.match(/<link\b[^>]*>/gi) || [];
  for (const link of links) {
    const rel = link.match(/\brel=["']([^"']+)["']/i)?.[1] || "alternate";
    const href = link.match(/\bhref=["']([^"']+)["']/i)?.[1];
    if (href && (!rel || rel === "alternate")) return decodeEntities(href);
  }
  return "";
}

export function parseFeedItems(xml: string, baseUrl: string, limit = 8): FeedCandidate[] {
  const blocks = (xml || "").match(/<(?:item|entry)\b[\s\S]*?<\/(?:item|entry)\s*>/gi) || [];
  const output: FeedCandidate[] = [];
  const seen = new Set<string>();
  for (const block of blocks) {
    if (output.length >= Math.max(1, Math.min(limit, 20))) break;
    const title = stripHtml(tagValue(block, ["title"]));
    const rawUrl = tagValue(block, ["link", "id", "guid"]).replace(/^<!\[CDATA\[|\]\]>$/g, "") ||
      atomHref(block);
    const href = rawUrl ? decodeEntities(rawUrl).replace(/^<!\[CDATA\[|\]\]>$/g, "").trim() : "";
    let url = "";
    try { url = new URL(href, baseUrl).toString(); } catch { continue; }
    if (!/^https?:$/i.test(new URL(url).protocol) || seen.has(url) || !title) continue;
    seen.add(url);
    const summary = stripHtml(tagValue(block, ["encoded", "content", "description", "summary"]));
    const published = tagValue(block, [
      "pubDate", "published", "updated", "date", "issued",
    ]).replace(/^<!\[CDATA\[|\]\]>$/g, "").trim();
    output.push({title, url, summary, publishedAt: published || null});
  }
  return output;
}

export function isLikelyArticleCandidate(title: string, url: string, homepage: string): boolean {
  const cleanTitle = stripHtml(title || "").toLowerCase();
  const blockedTitle = /^(home|homepage|about|about us|our history|history|contact|contact us|privacy policy|terms|search|login|register)(?:\s*[|–—:-].*)?$/i;
  if (!cleanTitle || blockedTitle.test(cleanTitle)) return false;
  let candidate: URL, base: URL;
  try {
    candidate = new URL(url, homepage);
    base = new URL(homepage);
  } catch { return false; }
  if (!["http:","https:"].includes(candidate.protocol)) return false;
  if (candidate.hostname.toLowerCase() !== base.hostname.toLowerCase()) return false;
  if (candidate.pathname === "/" || /\.(?:pdf|docx?|xlsx?|pptx?|zip|jpg|png|mp4|mp3)$/i.test(candidate.pathname)) return false;
  if (/^\/(?:about|history|contact|privacy|terms|category|tag|author|search|page|wp-admin|wp-content|wp-json|feed)(?:\/|$)/i.test(candidate.pathname)) return false;
  const hostBrand = base.hostname.replace(/^www\./i,"").split(".")[0].toLowerCase();
  if (cleanTitle.replace(/[^a-z0-9]/g,"") === hostBrand.replace(/[^a-z0-9]/g,"")) return false;
  if (cleanTitle.includes("our history") || cleanTitle.includes("privacy policy")) return false;
  return true;
}

export function canonicaliseUrl(raw: string): string {
  const parsed = new URL(raw);
  parsed.hash = "";
  for (const key of [...parsed.searchParams.keys()]) {
    if (/^(utm_.*|fbclid|gclid|mc_cid|mc_eid|ref|source)$/i.test(key)) {
      parsed.searchParams.delete(key);
    }
  }
  if (parsed.pathname.length > 1) parsed.pathname = parsed.pathname.replace(/\/$/, "");
  return parsed.toString();
}

/** Normalise an article URL to its publisher host for source-independence checks. */
export function canonicalPublisherHost(raw: string): string {
  try {
    const parsed = new URL(String(raw || ""));
    if (!["http:","https:"].includes(parsed.protocol)) return "";
    return parsed.hostname.toLowerCase().replace(/^www\./,"").replace(/\.$/,"");
  } catch {
    return "";
  }
}

type PublisherReportingIdentity = {
  source_id?: string | null;
  publisher?: string | null;
  syndication_group?: string | null;
  content_hash?: string | null;
  original_url?: string | null;
  canonical_url?: string | null;
  original_publisher_url?: string | null;
  feed_summary?: boolean;
};

function reportingIdentityKeys(article: PublisherReportingIdentity): Set<string> {
  const keys = new Set<string>();
  if (article.feed_summary) return keys;
  if (article.source_id) keys.add("source:" + article.source_id.trim());
  const publisher = String(article.publisher || "").normalize("NFKC")
    .toLocaleLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
  if (publisher && !["unknown", "unknown publisher", "n a", "na"].includes(publisher)) {
    keys.add("publisher:" + publisher);
  }
  if (article.syndication_group) keys.add("syndication:" + article.syndication_group);
  if (article.content_hash) keys.add("content:" + article.content_hash);
  for (const raw of [
    article.original_publisher_url,
    article.original_url,
    article.canonical_url,
  ]) {
    const host = canonicalPublisherHost(String(raw || ""));
    if (host) keys.add("host:" + host);
  }
  return keys;
}

/** Treat a publisher, its syndication copies and identical full text as one reporting origin. */
export function sharesPublisherReportingGroup(
  first: PublisherReportingIdentity,
  second: PublisherReportingIdentity,
): boolean {
  if (first.feed_summary || second.feed_summary) return false;
  const firstKeys = reportingIdentityKeys(first);
  const secondKeys = reportingIdentityKeys(second);
  for (const key of firstKeys) if (secondKeys.has(key)) return true;
  return false;
}

/** Only complete article pages can enter the independent story-link candidate queue. */
export function isEligibleStoryLinkArticle(
  title: string,
  url: string,
  body: string,
  feedSummary: boolean,
): boolean {
  if (feedSummary) return false;
  const wordCount = String(body || "").trim().split(/\s+/).filter(Boolean).length;
  if (wordCount < 60) return false;
  return isLikelyArticleCandidate(title, url, url);
}

export function scoreForDesk(title: string, body: string, keywords: unknown): {
  score: number;
  matched: string[];
} {
  const clean = Array.isArray(keywords) ? keywords : [];
  const hayTitle = (title || "").toLocaleLowerCase();
  const hayBody = (body || "").toLocaleLowerCase();
  let titleHits = 0;
  let bodyHits = 0;
  const matched: string[] = [];
  for (const raw of clean) {
    const term = String(raw || "").trim().toLocaleLowerCase();
    if (term.length < 2) continue;
    const escaped = term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const pattern = new RegExp(`(?:^|[^\\p{L}\\p{N}])${escaped}(?:$|[^\\p{L}\\p{N}])`, "u");
    const inTitle = pattern.test(hayTitle);
    const inBody = pattern.test(hayBody);
    if (inTitle || inBody) {
      matched.push(String(raw).trim());
      if (inTitle) titleHits++;
      if (inBody) bodyHits++;
    }
  }
  return {score: Math.min(100, titleHits * 25 + bodyHits * 8), matched};
}

export function buildResearchTimeline(startAtIso: string, durationMinutes: number): Array<{stage:string;scheduled_at:string}> {
  if (!Number.isInteger(durationMinutes) || durationMinutes < 1 || durationMinutes > 240) {
    throw new Error("Programme duration must be between 1 and 240 minutes");
  }
  const start = new Date(startAtIso);
  if (Number.isNaN(start.getTime())) throw new Error("Invalid programme start timestamp");
  const result = [
    {stage:"T_MINUS_24H",scheduled_at:new Date(start.getTime()-24*60*60_000).toISOString()},
    {stage:"T_MINUS_6H",scheduled_at:new Date(start.getTime()-6*60*60_000).toISOString()},
    {stage:"T_MINUS_2H",scheduled_at:new Date(start.getTime()-2*60*60_000).toISOString()},
    {stage:"T_MINUS_30M",scheduled_at:new Date(start.getTime()-30*60_000).toISOString()},
    {stage:"ON_AIR",scheduled_at:start.toISOString()},
  ];
  for (let minute=10; minute<durationMinutes; minute+=10) {
    result.push({
      stage:`ON_AIR_UPDATE_${String(minute).padStart(3,"0")}`,
      scheduled_at:new Date(start.getTime()+minute*60_000).toISOString(),
    });
  }
  result.push({
    stage:"AFTER_BROADCAST",
    scheduled_at:new Date(start.getTime()+durationMinutes*60_000).toISOString(),
  });
  return result;
}

export function missingResearchAssignmentSlugs(
  occurrenceId: string,
  requiredDeskSlugs: string[],
  existingAssignments: Array<{ occurrence_id: string; desk_slug: string }>,
): string[] {
  const existing = new Set(
    existingAssignments
      .filter(row => row.occurrence_id === occurrenceId)
      .map(row => row.desk_slug),
  );
  const seen = new Set<string>();
  return requiredDeskSlugs.filter(slug => {
    if (!slug || seen.has(slug) || existing.has(slug)) return false;
    seen.add(slug);
    return true;
  });
}

/**
 * A research task must never be reported as completed if no desk was assigned.
 * Archival snapshots remain valid for occurrences without desk rows.
 */
export function assertResearchAssignmentsPresent(
  stage: string,
  assignments: Array<{ desk_slug: string }> | null | undefined,
): void {
  if (stage === "AFTER_BROADCAST") return;
  const hasDesk = (assignments || []).some(row => Boolean(String(row?.desk_slug || "").trim()));
  if (!hasDesk) {
    throw new Error(
      `Research task ${stage} has no desk assignments; refusing to mark an empty research run complete.`,
    );
  }
}

export function routeResearchDesks(programmeSlug: string, themeAware: boolean, weekday: number): string[] {
  const all = [
    "nigerian-politics","african-international","energy-oil-gas","electricity-infrastructure",
    "business-corporate","financial-markets","technology-ai","science-innovation",
    "education-health","agriculture-environment","sports","entertainment-culture",
  ];
  if (["nigeria-morning-brief","nigeria-today","midday-news-update","evening-headlines","late-brief"].includes(programmeSlug)) return all;
  if (programmeSlug === "markets-money") return ["business-corporate","financial-markets"];
  if (programmeSlug === "the-agenda") return [
    "nigerian-politics","african-international","business-corporate",
    "energy-oil-gas","electricity-infrastructure",
  ];
  if (programmeSlug === "africa-world-brief") return [
    "african-international","business-corporate","agriculture-environment","energy-oil-gas",
  ];
  if (programmeSlug === "sports-culture") return ["sports","entertainment-culture"];
  if (programmeSlug === "visual-report") return ["science-innovation","technology-ai","agriculture-environment"];
  if (themeAware) {
    const routes = [
      ["energy-oil-gas","electricity-infrastructure","agriculture-environment"],
      ["nigerian-politics","african-international"],
      ["business-corporate","financial-markets"],
      ["technology-ai","science-innovation"],
      ["african-international","nigerian-politics","business-corporate","agriculture-environment"],
      ["education-health","agriculture-environment","entertainment-culture","sports"],
      all,
    ];
    return routes[weekday] || all;
  }
  return all;
}


export type NewsUrgency = {
  score:number;
  tier:"critical"|"high"|"standard";
  reason:string;
  matchedTerms:string[];
};

/** Explainable urgency score for newsroom attention, never a verification verdict. */
export function scoreNewsUrgency(
  headline:string,
  body:string = "",
  category:string = "",
): NewsUrgency {
  const text = `${headline || ""} ${String(body || "").slice(0,6000)} ${category || ""}`;
  const rules:Array<{score:number;reason:string;pattern:RegExp}> = [
    {score:100,reason:"Kidnapping or abduction",pattern:/\b(kidnap(?:ped|ping|pers)?|abduct(?:ed|ion|ors)?)\b/i},
    {score:98,reason:"Terrorism or insurgency",pattern:/\b(boko\s+haram|iswap|terror(?:ist|ism)?|insurgenc(?:y|ies)|suicide\s+bomb(?:er|ing)?)\b/i},
    {score:96,reason:"Armed attack or bombing",pattern:/\b(bomb(?:ing|ed)?|explosion|gunmen|armed\s+attack|mass\s+shooting|bandit(?:s|ry)?|hostage(?:s)?|ransom)\b/i},
    {score:92,reason:"Major public-safety incident",pattern:/\b(building\s+collapse|plane\s+crash|train\s+crash|multiple\s+fatalit(?:y|ies)|mass\s+casualt(?:y|ies)|stampede|bridge\s+collapse)\b/i},
    {score:88,reason:"National emergency or disaster",pattern:/\b(national\s+emergency|state\s+of\s+emergency|evacuation|major\s+flood|cholera\s+outbreak|epidemic|pandemic|disease\s+outbreak)\b/i},
    {score:78,reason:"Violent unrest or serious conflict",pattern:/\b(violent\s+unrest|riot(?:s|ing)?|communal\s+clash(?:es)?|ethnic\s+clash(?:es)?|insurrection|curfew|civil\s+unrest)\b/i},
    {score:72,reason:"Security or public-safety desk priority",pattern:/\b(security\s+alert|police\s+operation|military\s+operation|missing\s+children|school\s+attack|school\s+abduction)\b/i},
  ];
  const matched = rules.filter(rule=>rule.pattern.test(text)).sort((a,b)=>b.score-a.score);
  let score = matched[0]?.score || 0;
  const categoryText = String(category||"").toLowerCase();
  if (score < 70 && /\b(security|crime|emergency|public safety|disaster)\b/.test(categoryText)) {
    score = 70;
    matched.push({score:70,reason:"Security and public-safety desk priority",pattern:/security/});
  }
  const reasons = [...new Set(matched.map(item=>item.reason))];
  return {
    score,
    tier:score >= 90 ? "critical" : score >= 70 ? "high" : "standard",
    reason:reasons.join("; ") || "No emergency-language trigger",
    matchedTerms:reasons,
  };
}

/** Sources that report current events are polled ahead of low-frequency reference sites. */
export function newsSourcePriority(sourceType:string, authorityLevel:string, url:string): number {
  const type = String(sourceType||"").toLowerCase();
  const authority = String(authorityLevel||"").toLowerCase();
  const host = String(url||"").toLowerCase();
  const publisherRank = type === "news_publisher" ? 0 : type === "news_agency" ? 1 :
    type === "specialist_publication" ? 2 : 3;
  const authorityRank = authority === "primary" || authority === "regulator" ? 0 : 1;
  const nigeriaPublisher = /\.ng(?:\/|$)|\.com\.ng(?:\/|$)|tvcnews\.tv|arise\.tv|channelstv\.com|punchng\.com|premiumtimesng\.com|vanguardngr\.com|guardian\.ng|dailytrust\.com|thenationonlineng\.net|leadership\.ng|ait\.live/i.test(host);
  const nigeriaRank = nigeriaPublisher ? 0 : 1;
  return publisherRank * 10 + nigeriaRank * 2 + authorityRank;
}

export function segmentDurations(totalMinutes: number): number[] {
  if (!Number.isInteger(totalMinutes) || totalMinutes < 1 || totalMinutes > 240) {
    throw new Error("Programme duration must be an integer between 1 and 240 minutes");
  }
  if (totalMinutes === 30) return [2, 6, 5, 5, 4, 6, 2];
  if (totalMinutes === 60) return [3, 12, 10, 10, 8, 12, 5];
  if (totalMinutes === 15) return [2, 4, 3, 3, 3];
  const weights = [8, 24, 18, 16, 14, 14, 6];
  const allocated = weights.map(weight => Math.floor(totalMinutes * weight / 100));
  let remainder = totalMinutes - allocated.reduce((sum, value) => sum + value, 0);
  for (let i = 0; remainder > 0; i = (i + 1) % allocated.length) {
    allocated[i]++;
    remainder--;
  }
  return allocated.filter(value => value > 0);
}

const VISUAL_STOP_WORDS = new Set([
  "about","after","ahead","amid","before","between","from","have","into","over",
  "report","reports","says","said","their","there","these","this","that","with",
  "will","would","could","should","nigeria","nigerian","africa","african",
  "news","today","update","updates","latest","breaking","development","developments",
  "university","universities","school","schools","closed","announces","announced",
]);

export function commonsCandidateRelevanceScore(
  storyQuery: string,
  mediaTitle: string,
  mediaDescription: string,
): number {
  const tokens = (value: string) =>
    new Set((value || "").toLowerCase().normalize("NFKD")
      .replace(/[^\p{L}\p{N}]+/gu," ")
      .split(/\s+/)
      .filter(term=>term.length >= 4 && !VISUAL_STOP_WORDS.has(term)));
  const queryTokens = tokens(storyQuery);
  const mediaTokens = tokens(`${mediaTitle || ""} ${mediaDescription || ""}`);
  if (!queryTokens.size || !mediaTokens.size) return 0;
  let overlap = 0;
  for (const token of queryTokens) if (mediaTokens.has(token)) overlap++;
  return overlap;
}

/**
 * Conservative syndicated-copy similarity. This is a grouping hint, not a
 * statement that two outlets are independent or that a claim is true.
 */
export function syndicationTextSimilarity(left: string, right: string): number {
  const shingles = (value: string): Set<string> => {
    const tokens = (value || "").toLowerCase().normalize("NFKC")
      .replace(/[^\p{L}\p{N}]+/gu, " ")
      .trim().split(/\s+/)
      .filter(Boolean)
      .slice(0, 1800);
    const result = new Set<string>();
    if (tokens.length < 12) return result;
    for (let index = 0; index <= tokens.length - 5; index++) {
      result.add(tokens.slice(index, index + 5).join(" "));
    }
    return result;
  };
  const a = shingles(left);
  const b = shingles(right);
  if (!a.size || !b.size) return 0;
  let intersection = 0;
  for (const item of a) if (b.has(item)) intersection++;
  const union = a.size + b.size - intersection;
  return union ? intersection / union : 0;
}

export function buildVisualCue(asset: Record<string, unknown>, position: number): Record<string, unknown> {
  const mediaType = String(asset.media_type || "image");
  const approved = asset.reuse_approved === true &&
    !asset.illustrative_only &&
    ["public_domain","cc_by","cc_by_sa","licensed","permission_granted"].includes(
      String(asset.licence_status || ""),
    ) &&
    Boolean(asset.source_page_url) &&
    Boolean(asset.attribution_requirements);
  const credit = String(asset.attribution_requirements || "Creator/attribution not supplied");
  return {
    cue_order: position,
    asset_id: asset.id,
    media_type: mediaType,
    production_action: approved ? "switch_to_full_screen" : "hold_pending_editorial_and_rights_review",
    continue_presenter_audio: true,
    source_credit: credit,
    source_page_url: asset.source_page_url || null,
    original_media_url: asset.source_url || null,
    reuse_approved: approved,
    illustrative_only: asset.illustrative_only !== false,
    event_authenticity: asset.illustrative_only === true
      ? "illustrative_only_not_event_evidence"
      : "event_authenticity_unconfirmed",
    return_to_presenter: true,
  };
}

export function mapCommonsLicence(name: string, url: string, copyrighted: string): string {
  const value = `${name} ${url}`.toLowerCase();
  if (["false", "0", "no"].includes((copyrighted || "").toLowerCase()) ||
      value.includes("public domain") || value.includes("cc0")) return "public_domain";
  if (value.includes("by-sa")) return "cc_by_sa";
  if (value.includes("by-nc")) return "cc_by_nc";
  if (value.includes("by-nd")) return "cc_by_nd";
  if (value.includes("by 4") || value.includes("by 3") || value.includes("cc by")) return "cc_by";
  return name || url ? "licence_identified_review_required" : "unknown";
}


export function observationFeedPollIntervalMinutes(
  configuredMinutes: number | null | undefined,
  hasPreviousError: boolean,
): number {
  const configured = Number(configuredMinutes || 1440);
  const normalInterval = Number.isFinite(configured)
    ? Math.max(60, Math.floor(configured))
    : 1440;
  // A failed daily feed should retry hourly instead of sleeping for another day.
  return hasPreviousError ? Math.min(normalInterval, 60) : normalInterval;
}

export function boundedRetryDelayMs(retryAfter: string | null, attempt: number): number {
  if (attempt < 0 || attempt > 1) return 0;
  const parsed = Number(retryAfter || "");
  if (Number.isFinite(parsed) && parsed > 0) {
    return Math.min(5000, Math.max(1000, Math.round(parsed * 1000)));
  }
  return attempt === 0 ? 1000 : 2000;
}


export type ObservationCandidate = {
  metric_name: string;
  value_text: string;
  unit: string;
  reference_period: string | null;
};

/**
 * Extract only explicitly labelled numeric metrics from complete article text.
 * This is a candidate observation, not independent verification or a live quote.
 */
export function extractObservationCandidates(
  category: string,
  title: string,
  body: string,
): ObservationCandidate[] {
  const categoryKey = (category || "").toLowerCase();
  const fullText = [title || "", body || ""].join(". ").replace(/\s+/g, " ").trim();
  if (fullText.length < 100) return [];

  const specs: Array<{ metric: string; categories: string[]; pattern: RegExp; unit: (raw: string) => string }> = [
    {
      metric: "headline_inflation",
      categories: ["economy", "finance", "business"],
      pattern: /\bheadline inflation(?: rate)?\b[^.!?]{0,100}?\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(%|per cent|percent)(?![A-Za-z])/i,
      unit: () => "%",
    },
    {
      metric: "food_inflation",
      categories: ["economy", "finance", "business"],
      pattern: /\bfood inflation(?: rate)?\b[^.!?]{0,100}?\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(%|per cent|percent)(?![A-Za-z])/i,
      unit: () => "%",
    },
    {
      metric: "core_inflation",
      categories: ["economy", "finance", "business"],
      pattern: /\bcore inflation(?: rate)?\b[^.!?]{0,100}?\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(%|per cent|percent)(?![A-Za-z])/i,
      unit: () => "%",
    },
    {
      metric: "inflation_rate",
      categories: ["economy", "finance", "business"],
      pattern: /\binflation rate\b[^.!?]{0,100}?\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(%|per cent|percent)(?![A-Za-z])/i,
      unit: () => "%",
    },
    {
      metric: "monetary_policy_rate",
      categories: ["finance", "economy"],
      pattern: /(?:\bmonetary policy rate\b|\bMPR\b)[^.!?]{0,100}?\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(%|per cent|percent)(?![A-Za-z])/i,
      unit: () => "%",
    },
    {
      metric: "gdp_growth",
      categories: ["economy", "finance", "business"],
      pattern: /\b(?:real\s+)?GDP growth(?: rate)?\b[^.!?]{0,100}?\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(%|per cent|percent)(?![A-Za-z])/i,
      unit: () => "%",
    },
    {
      metric: "crude_oil_production",
      categories: ["energy"],
      pattern: /\b(?:crude oil production|oil production|daily crude oil output|crude output)\b[^.!?]{0,100}?\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(million barrels per day|mbpd|barrels per day|bpd)\b/i,
      unit: (raw) => /^(?:mbpd|million barrels per day)$/i.test(raw.trim())
        ? "million barrels per day" : "barrels per day",
    },
    {
      metric: "nuprc_rig_count_total",
      categories: ["energy"],
      pattern: /\b(\d{1,3})\s+rigs?\s+(?:(?:were|are|currently)\s+)?in (?:the )?country\b/i,
      unit: () => "rigs",
    },
    {
      metric: "nuprc_rig_count_total",
      categories: ["energy"],
      pattern: /\brig count\b[^.!?]{0,100}?\b(?:stands at|is|reached|was)\s+(\d{1,3})\b/i,
      unit: () => "rigs",
    },
    {
      metric: "nuprc_rig_count_active",
      categories: ["energy"],
      pattern: /\brig(?:s)?\b[^.!?]{0,120}?\b(\d{1,3})\s+(?:(?:(?:out )?of which|were|are)(?:\s+currently)?\s+)?(?:currently\s+)?active\b/i,
      unit: () => "rigs",
    },
    {
      metric: "electricity_generation",
      categories: ["electricity"],
      pattern: /\b(?:grid generation|power generation|electricity generation|available generation capacity)\b[^.!?]{0,100}?\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(MW|megawatts)\b/i,
      unit: () => "MW",
    },
    {
      metric: "ngx_market_capitalisation",
      categories: ["markets", "finance"],
      pattern: /\bmarket (?:capitalisation|capitalization)\b[^.!?]{0,100}?(?:₦|NGN|N)\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(trillion|trn|billion|bn|million|mn)\b/i,
      unit: (raw) => raw.toLowerCase().startsWith("tr") ? "NGN trillion"
        : raw.toLowerCase().startsWith("b") ? "NGN billion" : "NGN million",
    },
    {
      metric: "ngx_all_share_index",
      categories: ["markets", "finance"],
      pattern: /\b(?:NGX All[- ]Share Index|All[- ]Share Index|ASI)\b[^.!?]{0,100}?\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(index points|points|pts)\b/i,
      unit: () => "index points",
    },
    {
      metric: "public_debt",
      categories: ["economy", "finance", "business"],
      pattern: /\bpublic (?:sector )?debt\b[^.!?]{0,120}?(?:₦|NGN|N)\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(trillion|trn|billion|bn)\b/i,
      unit: (raw) => raw.toLowerCase().startsWith("tr") ? "NGN trillion" : "NGN billion",
    },
    {
      metric: "external_reserves_usd",
      categories: ["economy", "finance", "markets"],
      pattern: /\b(?:gross )?(?:external|foreign exchange) reserves\b[^.!?]{0,100}?\$\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(billion|bn|million|mn)\b/i,
      unit: (raw) => raw.toLowerCase().startsWith("b") ? "USD billion" : "USD million",
    },
    {
      metric: "unemployment_rate",
      categories: ["economy", "finance", "business"],
      pattern: /\bunemployment rate\b[^.!?]{0,100}?\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(%|per cent|percent)(?![A-Za-z])/i,
      unit: () => "%",
    },
    {
      metric: "poverty_rate",
      categories: ["economy", "finance", "business"],
      pattern: /\bpoverty rate\b[^.!?]{0,100}?\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(%|per cent|percent)(?![A-Za-z])/i,
      unit: () => "%",
    },
    {
      metric: "exchange_rate_ngn_usd",
      categories: ["economy", "finance", "markets"],
      pattern: /\b(?:exchange rate|naira (?:traded|stood|weakened|strengthened|exchanged))\b[^.!?]{0,100}?(?:₦|NGN|N)\s*(\d{1,4}(?:,\d{3})*(?:\.\d+)?)\s*(?:per|\/)\s*(?:US ?\$?|USD|dollar)\b/i,
      unit: () => "NGN per USD",
    },
    {
      metric: "petrol_pump_price",
      categories: ["energy", "economy", "business"],
      pattern: /\b(?:petrol|PMS)\s+(?:pump\s+)?price\b[^.!?]{0,100}?(?:₦|NGN|N)\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?)(?:\s*(?:per\s+litre|\/\s*litre))?/i,
      unit: () => "NGN per litre",
    },
    {
      metric: "electricity_tariff_ngn_kwh",
      categories: ["electricity", "finance", "business"],
      pattern: /\b(?:electricity|power) tariff\b[^.!?]{0,100}?(?:₦|NGN|N)\s*(\d{1,3}(?:\.\d+)?)\s*(?:\/\s*kWh|per\s+kWh|per\s+kilowatt.hour)\b/i,
      unit: () => "NGN per kWh",
    },
    {
      metric: "natural_gas_production",
      categories: ["energy"],
      pattern: /\b(?:natural gas production|gas production|gas output)\b[^.!?]{0,100}?\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(billion cubic feet per day|bscf\/?d|million standard cubic feet per day|mmscf\/?d)\b/i,
      unit: (raw) => /^(?:bscf|billion)/i.test(raw.trim())
        ? "billion cubic feet per day" : "million standard cubic feet per day",
    },
    {
      metric: "fiscal_deficit",
      categories: ["economy", "finance", "business"],
      pattern: /\bfiscal deficit\b[^.!?]{0,120}?(?:₦|NGN|N)\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(trillion|trn|billion|bn)\b/i,
      unit: (raw) => raw.toLowerCase().startsWith("tr") ? "NGN trillion" : "NGN billion",
    },
    {
      metric: "federal_government_revenue",
      categories: ["economy", "finance", "business"],
      pattern: /\b(?:federal government|FG) revenue\b[^.!?]{0,120}?(?:₦|NGN|N)\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(trillion|trn|billion|bn)\b/i,
      unit: (raw) => raw.toLowerCase().startsWith("tr") ? "NGN trillion" : "NGN billion",
    },
  ];

  const sentences = fullText.split(/(?<=[.!?])\s+/).filter(Boolean);
  const results: ObservationCandidate[] = [];
  const seen = new Set<string>();
  const periodPattern = /\b(?:Q[1-4]\s*20\d{2}|20\d{2}\s*Q[1-4]|(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+20\d{2})\b/i;

  for (const sentence of sentences) {
    const matched: ObservationCandidate[] = [];
    for (const spec of specs) {
      // General desk articles can contain explicit economic/energy indicators too.
      // Extraction still requires the full labelled metric and unit pattern below.
      if (!spec.categories.includes(categoryKey) && categoryKey !== "general") continue;
      const match = sentence.match(spec.pattern);
      if (!match?.[1]) continue;
      // Do not store forecasts, policy promises, campaign pledges or targets as
      // observed values. Those require a distinct projection/policy dataset.
      if (/\b(?:promised?|pledged?|proposed?|proposal|would|could|should|target(?:ed|s|ing)?|goal|aim(?:ed|s)?|forecast(?:ed)?|projected|estimated?|expected to|if elected|campaign)\b/i.test(sentence)) continue;
      if (spec.metric === "inflation_rate" &&
          /\b(?:headline|food|core)\s+inflation\b/i.test(sentence)) continue;
      matched.push({
        metric_name: spec.metric,
        value_text: match[1],
        unit: spec.unit(match[2] || ""),
        reference_period: sentence.match(periodPattern)?.[0] || null,
      });
    }
    for (const item of matched) {
      const key = [item.metric_name, item.value_text, item.unit, item.reference_period || ""].join("|");
      if (seen.has(key)) continue;
      seen.add(key);
      results.push(item);
    }
  }
  return results.slice(0, 20);
}


const STORY_TITLE_STOPWORDS = new Set([
  "about","after","amid","among","and","are","around","before","being","been","between",
  "but","could","from","have","into","its","more","over","says","said","that","the","their",
  "them","there","these","this","through","under","was","were","will","with","would","what",
  "when","where","which","while","who","why","how","for","has","had","not","also","than",
  "nigeria","nigerian","africa","african",
]);

/**
 * Conservative title-only story linking. A match is a candidate for shared
 * dossier evidence, never a verification decision. It deliberately favours
 * precision over recall to avoid merging unrelated reports.
 */
export function isHeadlineBodyConsistent(headline: string, body: string): boolean {
  if (!headline || !body) return false;
  // At least two meaningful title terms must be present in the extracted body.
  // This catches wrong-page/cache contamination without relying on the LLM.
  return scoreRelatedStoryTitles(headline, body.slice(0, 12000)) >= 0.18;
}

export function minimumStoryCandidateScore(category: string): number {
  return String(category || "").toLowerCase() === "general" ? 0.64 : 0.72;
}

export function scoreRelatedStoryTitles(first: string, second: string): number {
  const tokens = (value: string) => new Set(
    String(value || "").toLowerCase().match(/[\p{L}\p{N}]{3,}/gu)?.filter(token =>
      !STORY_TITLE_STOPWORDS.has(token)
    ) || [],
  );
  const a = tokens(first);
  const b = tokens(second);
  if (a.size < 2 || b.size < 2) return 0;
  const shared = [...a].filter(token => b.has(token)).length;
  if (shared < 2) return 0;
  const dice = (2 * shared) / (a.size + b.size);
  const overlap = shared / Math.min(a.size, b.size);
  return Math.round(Math.max(dice, overlap * 0.85) * 100) / 100;
}


export type NuprcRigObservation = {
  metric_name:string;
  value_text:string;
  unit:string;
  reference_period:string;
  published_at:string;
  publication_timestamp_precision:"date";
  source_record_id:string;
};

function nuprcMonthKey(value: unknown): string | null {
  // Spreadsheet libraries can return Date-like values across module realms,
  // where instanceof Date is not reliable.
  if (value && typeof value === "object") {
    const candidate = value as {
      getTime?: () => number;
      getUTCFullYear?: () => number;
      getUTCMonth?: () => number;
    };
    if (typeof candidate.getTime === "function" &&
        typeof candidate.getUTCFullYear === "function" &&
        typeof candidate.getUTCMonth === "function") {
      const timestamp = candidate.getTime.call(value);
      const year = candidate.getUTCFullYear.call(value);
      const month = candidate.getUTCMonth.call(value) + 1;
      if (Number.isFinite(timestamp) && year >= 2000 && year <= 2099 &&
          month >= 1 && month <= 12) {
        return String(year) + "-" + String(month).padStart(2,"0");
      }
    }
  }
  if (typeof value === "number" && Number.isFinite(value)) {
    // Excel's default 1900 date system counts days from 1899-12-30.
    // Use the serial directly instead of XLSX.SSF, which is not exported
    // by the runtime bundle used by the Edge Function.
    const excelEpochUtc = Date.UTC(1899,11,30);
    const date = new Date(excelEpochUtc + Math.floor(value) * 86_400_000);
    const year = date.getUTCFullYear();
    const month = date.getUTCMonth() + 1;
    if (!Number.isNaN(date.getTime()) && year >= 2000 && year <= 2099 &&
        month >= 1 && month <= 12) {
      return String(year) + "-" + String(month).padStart(2,"0");
    }
  }
  const text = String(value ?? "").trim();
  // Support month labels, Excel-exported ISO dates, and ISO timestamps.
  const iso = text.match(/^(20\d{2})[-/](0?[1-9]|1[0-2])(?:[-/](0?[1-9]|[12]\d|3[01]))?(?:[T\s].*)?$/);
  if (iso) {
    const year = Number(iso[1]);
    const month = Number(iso[2]);
    const day = Number(iso[3] || "1");
    const dateText = iso[1] + "-" + String(month).padStart(2,"0") + "-" +
      String(day).padStart(2,"0") + "T00:00:00.000Z";
    const parsed = new Date(dateText);
    if (!Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0,10) === dateText.slice(0,10)) {
      return String(year) + "-" + String(month).padStart(2,"0");
    }
    return null;
  }

  const named = text.match(/^(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)[\s/-]+(\d{2}|20\d{2})$/i);
  if (!named) return null;
  const monthKeys = ["jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec"];
  const monthIndex = monthKeys.indexOf(named[1].slice(0,3).toLowerCase());
  const yearToken = named[2];
  const year = yearToken.length === 2 ? Number("20"+yearToken) : Number(yearToken);
  if (monthIndex < 0 || year < 2000 || year > 2099) return null;
  return String(year) + "-" + String(monthIndex+1).padStart(2,"0");
}

function nuprcNonNegativeInteger(value: unknown): number | null {
  if (value === null || value === undefined || value === "") return null;
  const parsed = typeof value === "number" ? value : Number(String(value).replace(/,/g,"").trim());
  return Number.isFinite(parsed) && Number.isInteger(parsed) && parsed >= 0 ? parsed : null;
}

/**
 * Parse the NUPRC public rig-disposition workbook. All row totals must reconcile:
 * active + standby + stacked + rig-move = total rigs; active + non-active = total vessels.
 * A changed workbook layout or an inconsistent total is rejected rather than guessed.
 */
export function parseNuprcRigDispositionXlsx(
  data: Uint8Array,
  documentId: string,
  publishedAt: string,
): NuprcRigObservation[] {
  const workbook = XLSX.read(data,{type:"array",cellDates:true});
  const sheetName = workbook.SheetNames[0];
  if (!sheetName) throw new Error("NUPRC rig-disposition workbook contains no worksheets.");
  const sheet = workbook.Sheets[sheetName];
  const matrix = XLSX.utils.sheet_to_json(sheet,{header:1,raw:true,defval:null}) as unknown[][];
  // NUPRC publishes both a compact summary workbook (Month on the first
  // header row, grouped headings above the metrics) and older two-row layouts.
  // Accept only the known paired header shapes; never guess column positions.
  let headerIndex = -1;
  let groupHeader: unknown[] | null = null;
  let columnHeader: unknown[] | null = null;
  let dataStartIndex = -1;
  for (let index=0; index<matrix.length-1; index++) {
    const current = matrix[index] || [];
    const next = matrix[index+1] || [];
    const currentFirst = String(current[0] ?? "").trim().toLowerCase();
    const nextFirst = String(next[0] ?? "").trim().toLowerCase();
    const currentSecond = String(current[1] ?? "").trim().toLowerCase();
    const nextSecond = String(next[1] ?? "").trim().toLowerCase();
    if (currentFirst === "month" && currentSecond.includes("rig count") &&
        nextSecond === "active") {
      headerIndex = index;
      groupHeader = current;
      columnHeader = next;
      dataStartIndex = index+2;
      break;
    }
    if (nextFirst === "month" && nextSecond === "active" &&
        currentSecond.includes("rig count")) {
      headerIndex = index+1;
      groupHeader = current;
      columnHeader = next;
      dataStartIndex = index+2;
      break;
    }
  }
  if (headerIndex < 0 || !groupHeader || !columnHeader) {
    throw new Error("NUPRC rig-disposition workbook is missing its recognised Month / grouped metric headers.");
  }
  if (!String(groupHeader[1] ?? "").toLowerCase().includes("rig count") ||
      !String(groupHeader[6] ?? "").toLowerCase().includes("vessel") ||
      ["active","standby","stacked","rig move","total","active","non-active","total"]
        .some((expected,index)=>String(columnHeader![index+1] ?? "").trim().toLowerCase() !== expected)) {
    throw new Error("NUPRC rig-disposition workbook has an unrecognised grouped-column layout.");
  }
  const output:NuprcRigObservation[] = [];
  const fields:Array<[string,number,string]> = [
    ["nuprc_rig_count_active",1,"rigs"],
    ["nuprc_rig_count_standby",2,"rigs"],
    ["nuprc_rig_count_stacked",3,"rigs"],
    ["nuprc_rig_count_moving",4,"rigs"],
    ["nuprc_rig_count_total",5,"rigs"],
    ["nuprc_vessel_count_active",6,"vessels"],
    ["nuprc_vessel_count_non_active",7,"vessels"],
    ["nuprc_vessel_count_total",8,"vessels"],
  ];
  const publicationDate = String(publishedAt || "").slice(0,10);
  if (!/^20\d{2}-\d{2}-\d{2}$/.test(publicationDate)) {
    throw new Error("NUPRC report catalogue did not provide a valid document publication date.");
  }
  const publicationDateValue = new Date(publicationDate + "T00:00:00.000Z");
  if (Number.isNaN(publicationDateValue.getTime()) ||
      publicationDateValue.toISOString().slice(0,10) !== publicationDate) {
    throw new Error("NUPRC report catalogue supplied an impossible document publication date.");
  }
  const seen = new Set<string>();
  for (const row of matrix.slice(dataStartIndex)) {
    const period = nuprcMonthKey(row?.[0]);
    if (!period) continue;
    const values = fields.map(([,column])=>nuprcNonNegativeInteger(row?.[column]));
    if (values.some(value=>value===null)) {
      throw new Error(`NUPRC rig-disposition row ${period} contains missing or non-integer counts.`);
    }
    if (seen.has(period)) throw new Error(`NUPRC workbook contains duplicate month ${period}.`);
    seen.add(period);
    if (values[0]!+values[1]!+values[2]!+values[3]! !== values[4]) {
      throw new Error(`NUPRC rig-count totals do not reconcile for ${period}.`);
    }
    if (values[5]!+values[6]! !== values[7]) {
      throw new Error(`NUPRC vessel-count totals do not reconcile for ${period}.`);
    }
    for (let index=0;index<fields.length;index++) {
      const [metric_name,,unit] = fields[index];
      output.push({
        metric_name,
        value_text:String(values[index]!),
        unit,
        reference_period:period,
        published_at:publicationDate+"T00:00:00.000Z",
        publication_timestamp_precision:"date",
        source_record_id:`${documentId}:${period}:${metric_name}`,
      });
    }
  }
  if (!output.length) throw new Error("NUPRC rig-disposition workbook contained no recognised monthly rows.");
  return output;
}

export type CbnStructuredObservation = {
  metric_name: string;
  value_text: string;
  unit: string;
  reference_period: string;
  published_at: string;
  publication_timestamp_precision: "date";
  source_record_id: string;
};

function cbnIsoDate(raw: unknown): string | null {
  const value = String(raw ?? "").trim();
  const iso = value.match(/^(20\d{2})-(\d{1,2})-(\d{1,2})(?:[T\s].*)?$/);
  if (iso) {
    const month = Number(iso[2]);
    const day = Number(iso[3]);
    if (month < 1 || month > 12 || day < 1 || day > 31) return null;
    return `${iso[1]}-${String(month).padStart(2,"0")}-${String(day).padStart(2,"0")}`;
  }
  const named = value.match(/^([A-Za-z]+)[-\s](\d{1,2})[-\s](20\d{2})$/);
  if (named) {
    const months: Record<string,string> = {
      january:"01",february:"02",march:"03",april:"04",may:"05",june:"06",
      july:"07",august:"08",september:"09",october:"10",november:"11",december:"12",
    };
    const month = months[named[1].toLowerCase()];
    const day = Number(named[2]);
    if (!month || day < 1 || day > 31) return null;
    return `${named[3]}-${month}-${String(day).padStart(2,"0")}`;
  }
  return null;
}

function cbnPositiveNumber(value: unknown): string | null {
  const parsed = typeof value === "number"
    ? value
    : Number(String(value ?? "").replace(/,/g,"").trim());
  return Number.isFinite(parsed) && parsed > 0 ? String(parsed) : null;
}

function latestCbnRecords(records: unknown): Array<{date:string;record:Record<string,unknown>}> {
  if (!Array.isArray(records)) throw new Error("Unexpected CBN response: expected a JSON array.");
  const latest = new Map<string,{id:number;record:Record<string,unknown>}>();
  for (const raw of records) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) continue;
    const record = raw as Record<string,unknown>;
    const date = cbnIsoDate(record.ratedate);
    if (!date) continue;
    const numericId = Number(record.id ?? 0);
    const candidateId = Number.isFinite(numericId) ? numericId : 0;
    const previous = latest.get(date);
    if (!previous || candidateId >= previous.id) latest.set(date,{id:candidateId,record});
  }
  return [...latest.entries()]
    .map(([date,row])=>({date,record:row.record}))
    .sort((a,b)=>b.date.localeCompare(a.date))
    .slice(0,7);
}

/** Parse CBN's public NFEM JSON feed. It is source-native data, not article inference. */
export function parseCbnNfemFeed(records: unknown): CbnStructuredObservation[] {
  if (!Array.isArray(records)) throw new Error("Unexpected CBN NFEM response: expected a JSON array.");
  if (records.length && !records.some(row => row && typeof row === "object" && "weightedAvgRate" in row && "ratedate" in row)) {
    throw new Error("Unexpected CBN NFEM response schema: weightedAvgRate/ratedate fields are missing.");
  }
  const output: CbnStructuredObservation[] = [];
  for (const {date,record} of latestCbnRecords(records)) {
    const metrics: Array<[string,unknown,string]> = [
      ["exchange_rate_ngn_usd",record.weightedAvgRate,"NGN per USD (NFEM volume-weighted average)"],
      ["nfem_high_ngn_usd",record.highestrate,"NGN per USD"],
      ["nfem_low_ngn_usd",record.lowestrate,"NGN per USD"],
      ["nfem_close_ngn_usd",record.closingrate,"NGN per USD"],
      ["nfem_simple_avg_ngn_usd",record.simpleAvgRate,"NGN per USD"],
    ];
    for (const [metric_name,rawValue,unit] of metrics) {
      const value_text = cbnPositiveNumber(rawValue);
      if (!value_text) continue;
      output.push({
        metric_name,value_text,unit,
        reference_period:date,
        published_at:`${date}T00:00:00.000Z`,
        publication_timestamp_precision:"date",
        source_record_id:String(record.id ?? date),
      });
    }
  }
  return output;
}

/** Parse the CBN exchange-rate table's official central rate, keeping USD distinct from NFEM. */
export function parseCbnExchangeRateFeed(records: unknown): CbnStructuredObservation[] {
  if (!Array.isArray(records)) throw new Error("Unexpected CBN exchange-rate response: expected a JSON array.");
  if (records.length && !records.some(row => row && typeof row === "object" && "currency" in row && "ratedate" in row && "centralrate" in row)) {
    throw new Error("Unexpected CBN exchange-rate response schema: currency/ratedate/centralrate fields are missing.");
  }
  // The exchange-rate feed carries multiple currencies per date. Filter USD
  // before date de-duplication so a later EUR row cannot replace the USD row.
  const usdRows = records.filter((row) => row && typeof row === "object" &&
    String((row as Record<string,unknown>).currency ?? "").trim().toUpperCase() === "US DOLLAR");
  const latest = latestCbnRecords(usdRows);
  return latest.flatMap(({date,record}) => {
    const value_text = cbnPositiveNumber(record.centralrate);
    if (!value_text) return [];
    return [{
      metric_name:"cbn_central_rate_ngn_usd",
      value_text,
      unit:"NGN per USD (CBN central rate)",
      reference_period:date,
      published_at:`${date}T00:00:00.000Z`,
      publication_timestamp_precision:"date",
      source_record_id:String(record.id ?? date),
    }];
  });
}

export type NbsCpiObservation = {
  metric_name:string;
  value_text:string;
  unit:string;
  reference_period:string;
  published_at:string;
  publication_timestamp_precision:"date";
  source_record_id:string;
};

export function parseNbsCpiReleasePeriod(title: string): string | null {
  const months = ["january","february","march","april","may","june","july","august","september","october","november","december"];
  const match = String(title || "").match(/\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(20\d{2})\s+CPI\s+Report\b/i);
  if (!match) return null;
  const month = months.indexOf(match[1].toLowerCase()) + 1;
  const year = Number(match[2]);
  if (month < 1 || month > 12 || year < 2000 || year > 2099) return null;
  return String(year) + "-" + String(month).padStart(2,"0");
}

/**
 * Parse the official NBS CPI release bundle. The archive contains a PDF and
 * one Excel workbook; only the labelled national Table1 is used here.
 * The output is restricted to the latest reporting month in the workbook.
 */
export function parseNbsCpiZip(
  archiveBytes: Uint8Array,
  documentId: string,
  publishedAt: string,
): NbsCpiObservation[] {
  if (archiveBytes.byteLength < 100 || archiveBytes.byteLength > 20*1024*1024) {
    throw new Error("NBS CPI ZIP size was outside the allowed 100B–20MB range.");
  }
  const publicationDate = String(publishedAt || "").slice(0,10);
  if (!/^20\d{2}-\d{2}-\d{2}$/.test(publicationDate)) {
    throw new Error("NBS CPI catalogue did not provide a valid publication date.");
  }
  const publicationDateValue = new Date(publicationDate + "T00:00:00.000Z");
  if (Number.isNaN(publicationDateValue.getTime()) ||
      publicationDateValue.toISOString().slice(0,10) !== publicationDate) {
    throw new Error("NBS CPI catalogue supplied an impossible publication date.");
  }
  if (!String(documentId || "").trim()) {
    throw new Error("NBS CPI catalogue document identifier is missing.");
  }

  const archive = unzipSync(archiveBytes);
  const workbookNames = Object.keys(archive).filter(name=>/\.xlsx$/i.test(name));
  const preferred = workbookNames.filter(name=>/(^|\/)cpi_1new_[^/]*\.xlsx$/i.test(name));
  const workbookName = preferred.length === 1
    ? preferred[0]
    : workbookNames.length === 1 ? workbookNames[0] : "";
  if (!workbookName) {
    throw new Error("NBS CPI ZIP must contain one unambiguous CPI Excel workbook.");
  }
  const workbookBytes = archive[workbookName];
  if (!workbookBytes || workbookBytes.byteLength < 100 || workbookBytes.byteLength > 20*1024*1024) {
    throw new Error("NBS CPI Excel workbook size was outside the allowed 100B–20MB range.");
  }

  const workbook = XLSX.read(workbookBytes,{type:"array",cellDates:false});
  const sheetName = workbook.SheetNames.find(name=>name.trim().toLowerCase()==="table1");
  if (!sheetName) throw new Error("NBS CPI workbook is missing the national Table1 sheet.");
  const matrix = XLSX.utils.sheet_to_json(
    workbook.Sheets[sheetName],{header:1,raw:true,defval:null},
  ) as unknown[][];
  const groupHeaders = matrix[1] || [];
  const metricHeaders = matrix[2] || [];
  const normalise = (value:unknown)=>String(value ?? "").replace(/\s+/g," ").trim().toLowerCase();
  const expectedGroups = [
    [2,"all items index"],
    [7,"all items less farm produce"],
    [12,"food"],
    [17,"all items less farm produce and energy"],
  ] as const;
  for (const [column,label] of expectedGroups) {
    if (!normalise(groupHeaders[column]).includes(label)) {
      throw new Error("NBS CPI Table1 contains an unrecognised grouped heading at column " + column + ".");
    }
  }
  const expectedSubheaders = [
    "monthly","12-month average","month-on change (%)","year-on change (%)","12-month average change (%)",
  ];
  for (const start of [2,7,12,17]) {
    for (let offset=0;offset<expectedSubheaders.length;offset++) {
      if (normalise(metricHeaders[start+offset]) !== expectedSubheaders[offset]) {
        throw new Error("NBS CPI Table1 has an unrecognised metric label at column " + (start+offset) + ".");
      }
    }
  }

  const monthNumbers:Record<string,string> = {
    jan:"01",january:"01",feb:"02",february:"02",mar:"03",march:"03",
    apr:"04",april:"04",may:"05",jun:"06",june:"06",jul:"07",july:"07",
    aug:"08",august:"08",sep:"09",sept:"09",september:"09",
    oct:"10",october:"10",nov:"11",november:"11",dec:"12",december:"12",
  };
  let currentYear = 0;
  const datedRows:Array<{period:string;row:unknown[]}> = [];
  for (const row of matrix.slice(4)) {
    const yearCell = String(row?.[0] ?? "").trim();
    if (yearCell) {
      const year = Number(yearCell);
      if (Number.isInteger(year) && year >= 2000 && year <= 2099) currentYear = year;
    }
    const monthName = String(row?.[1] ?? "").trim().toLowerCase();
    const month = monthNumbers[monthName];
    if (!currentYear || !month) continue;
    const period = String(currentYear) + "-" + month;
    const serialDate = Number(row?.[22]);
    if (Number.isFinite(serialDate) && serialDate > 0) {
      const date = new Date(Date.UTC(1899,11,30) + Math.floor(serialDate)*86_400_000);
      if (date.getUTCFullYear() !== currentYear ||
          String(date.getUTCMonth()+1).padStart(2,"0") !== month) {
        throw new Error("NBS CPI Table1 date serial does not match its year/month label for " + period + ".");
      }
    }
    datedRows.push({period,row});
  }
  datedRows.sort((a,b)=>a.period.localeCompare(b.period));
  const latest = datedRows.at(-1);
  if (!latest) throw new Error("NBS CPI Table1 contains no recognised monthly reporting rows.");
  if (latest.period >= publicationDate.slice(0,7)) {
    throw new Error("NBS CPI release period must precede its publication month.");
  }

  const groups:Array<{start:number;metrics:[string,string,string,string,string]}> = [
    {start:2,metrics:[
      "cpi_all_items_index",
      "cpi_all_items_12_month_average_index",
      "headline_inflation_month_on_month",
      "headline_inflation",
      "headline_inflation_12_month_average",
    ]},
    {start:7,metrics:[
      "all_items_less_farm_produce_cpi_index",
      "all_items_less_farm_produce_cpi_12_month_average_index",
      "all_items_less_farm_produce_inflation_month_on_month",
      "all_items_less_farm_produce_inflation",
      "all_items_less_farm_produce_inflation_12_month_average",
    ]},
    {start:12,metrics:[
      "food_cpi_index",
      "food_cpi_12_month_average_index",
      "food_inflation_month_on_month",
      "food_inflation",
      "food_inflation_12_month_average",
    ]},
    {start:17,metrics:[
      "core_cpi_index",
      "core_cpi_12_month_average_index",
      "core_inflation_month_on_month",
      "core_inflation",
      "core_inflation_12_month_average",
    ]},
  ];
  const output:NbsCpiObservation[] = [];
  for (const group of groups) {
    for (let offset=0;offset<group.metrics.length;offset++) {
      const metric_name = group.metrics[offset];
      const raw = latest.row[group.start+offset];
      const value = typeof raw === "number" ? raw : Number(String(raw ?? "").replace(/,/g,"").trim());
      if (!Number.isFinite(value)) {
        throw new Error("NBS CPI latest month is missing a numeric value for " + metric_name + ".");
      }
      const indexMetric = metric_name.endsWith("_index");
      output.push({
        metric_name,
        value_text:String(Number(value.toFixed(6))),
        unit:indexMetric ? "index points (2024=100)" : "%",
        reference_period:latest.period,
        published_at:publicationDate + "T00:00:00.000Z",
        publication_timestamp_precision:"date",
        source_record_id:String(documentId) + ":" + latest.period + ":" + metric_name,
      });
    }
  }
  if (output.length !== 20) throw new Error("NBS CPI parser did not produce all 20 national metrics.");
  return output;
}

export function observationFreshnessWindowMinutes(metricName: string): number {
  switch (metricName) {
    case "electricity_generation":
    case "ngx_all_share_index":
      return 60;
    case "crude_oil_production":
    case "ngx_market_capitalisation":
      return 1440;
    case "nuprc_rig_count_active":
    case "nuprc_rig_count_standby":
    case "nuprc_rig_count_stacked":
    case "nuprc_rig_count_moving":
    case "nuprc_rig_count_total":
    case "nuprc_vessel_count_active":
    case "nuprc_vessel_count_non_active":
    case "nuprc_vessel_count_total":
      return 43200;
    case "headline_inflation":
    case "headline_inflation_month_on_month":
    case "headline_inflation_12_month_average":
    case "food_inflation":
    case "food_inflation_month_on_month":
    case "food_inflation_12_month_average":
    case "core_inflation":
    case "core_inflation_month_on_month":
    case "core_inflation_12_month_average":
    case "all_items_less_farm_produce_inflation":
    case "all_items_less_farm_produce_inflation_month_on_month":
    case "all_items_less_farm_produce_inflation_12_month_average":
    case "cpi_all_items_index":
    case "cpi_all_items_12_month_average_index":
    case "all_items_less_farm_produce_cpi_index":
    case "all_items_less_farm_produce_cpi_12_month_average_index":
    case "food_cpi_index":
    case "food_cpi_12_month_average_index":
    case "core_cpi_index":
    case "core_cpi_12_month_average_index":
    case "inflation_rate":
    case "monetary_policy_rate":
    case "external_reserves_usd":
      return 43200;
    case "public_debt":
    case "fiscal_deficit":
    case "federal_government_revenue":
    case "poverty_rate":
    case "unemployment_rate":
    case "gdp_growth":
      return 129600;
    // CBN publishes daily rates by business date, not a timestamp. A
    // 96-hour window allows a Friday publication to remain the latest
    // expected publication over a normal Saturday/Sunday closure.
    case "exchange_rate_ngn_usd":
    case "cbn_central_rate_ngn_usd":
    case "nfem_high_ngn_usd":
    case "nfem_low_ngn_usd":
    case "nfem_close_ngn_usd":
    case "nfem_simple_avg_ngn_usd":
      return 5760;
    case "petrol_pump_price":
    case "electricity_tariff_ngn_kwh":
    case "natural_gas_production":
      return 1440;
    default:
      return 1440;
  }
}

export function observationRecordIdFromHash(hash: string): string {
  const hex = String(hash || "").toLowerCase().replace(/[^0-9a-f]/g, "");
  if (hex.length < 32) throw new Error("Observation hash must contain at least 32 hexadecimal characters");
  const value = hex.slice(0, 32);
  return [
    value.slice(0, 8),
    value.slice(8, 12),
    value.slice(12, 16),
    value.slice(16, 20),
    value.slice(20, 32),
  ].join("-");
}
