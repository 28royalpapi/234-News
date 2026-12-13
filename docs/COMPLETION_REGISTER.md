# 234 News operational completion register

**Audit date:** 13 December 2026  
**Repository:** `28royalpapi/234-News`  
**Backend:** Supabase project `wracxqavqktpqwidwuih`

## How status is assigned

A requirement is marked **COMPLETE** only when its required capability is operational and has supporting implementation or runtime evidence. Otherwise it is **NOT COMPLETE**. A schema, API route, source count, queued task, draft or passing unit test alone does not make an end-to-end newsroom capability complete.

## Original newsroom prompt register: items 1–17

The verbatim text of the original numbered prompts 1–17 was supplied in a separate GPT interface and is not present in the accessible 234 News repository or this conversation's files. The following 1–17 headings are therefore a **reconstruction of the first newsroom scope from the repository README, deployment guide, migrations and live backend**, not a claim that these are the original prompt titles or exact wording.

| No. | Reconstructed requirement | Status | Evidence and reason |
|---:|---|---|---|
| 1 | Nigerian-first newsroom configuration and Africa/Lagos time zone | **COMPLETE** | The application and programme scheduler use Africa/Lagos; the live database contains newsroom programme and occurrence records. |
| 2 | Programme catalogue, weekly timetable and editorial themes | **COMPLETE** | 13 active programmes and 7 editorial themes are seeded in the live database. |
| 3 | Specialist research desks and newsroom director assignment | **COMPLETE** | 12 active research desks and 668 persisted desk assignments are present. |
| 4 | Advance research scheduling and programme checkpoints | **COMPLETE** | 138 programme occurrences and 1,219 research tasks are persisted; the autonomous worker and minute cron are active. |
| 5 | Source registry and public-source discovery | **NOT COMPLETE** | The registry and discovery code exist, but sources have blocked and failed retrievals; source coverage and successful recurring retrieval are not complete across the intended publishers and institutions. |
| 6 | Full-text article retrieval, crawler fallback and ingestion quality | **NOT COMPLETE** | 322 article records exist, but feed summaries and incomplete retrievals must remain distinct from full text; the hosted Edge worker does not run the Python Trafilatura/Crawl4AI/Playwright chain. |
| 7 | Story dossiers and source/evidence provenance | **NOT COMPLETE** | 238 story records and 252 evidence records exist, but the dossiers have not passed the full editorial verification and approval workflow. |
| 8 | Independent story collaboration and corroboration | **NOT COMPLETE** | Candidate discovery and a review queue operate; same-host and reverse-pair safeguards were added. There are 12 candidate-link evidence rows, but no story has been promoted to corroborated or primary-confirmed status. |
| 9 | Claim verification, corrections and editorial decision history | **NOT COMPLETE** | Review, correction and decision APIs exist and are exercised by CI, but all 238 live stories remain unverified and the live correction/editorial-decision tables have no records. |
| 10 | Structured source observations | **NOT COMPLETE** | Two official CBN JSON feeds have produced 42 source-native observations, and an inspected CBN monetary-policy communiqué contributed 7 additional observations. The table has 52 records overall and zero editor-verified observations. The NBS/NUPRC/NERC/NGX and other required primary feeds are not yet operational. |
| 11 | AI-generated research and research synthesis | **NOT COMPLETE** | 292 briefs are marked extractive-review-required and 16 await an AI model. A persistent private Ollama inference service is not configured; extractive digests are not generative AI research. |
| 12 | Visual research, image provenance and broadcast rights clearance | **NOT COMPLETE** | 11 visual assets are stored; zero are rights-approved and all 11 are illustrative-only. Candidate search does not constitute broadcast clearance. |
| 13 | Complete programme rundowns and presenter scripts | **NOT COMPLETE** | 31 rundown records and 213 segments exist, but all rundowns are drafts, all 213 segment narration fields are empty, and zero segments are approved. |
| 14 | Broadcast clearance and operational programme production | **NOT COMPLETE** | No complete, approved presenter script plus rights-cleared visual package has been demonstrated in a real programme. |
| 15 | Post-broadcast archive and programme snapshots | **COMPLETE** | 37 programme archive records exist. The archive workflow has an after-broadcast gate and preserves programme snapshots. |
| 16 | Operator dashboard and newsroom API | **NOT COMPLETE** | The FastAPI dashboard and operator APIs exist and are exercised by CI, but no public hosted 234 News dashboard/API deployment is connected to the repository. |
| 17 | Persistent cloud execution and scheduled newsroom worker | **COMPLETE** | The live `newsroom-worker` Edge Function is version 12; the `234-newsroom-autonomous-worker` cron is active every minute. The separate interview-fallback cron is also active. This does not mean the full Python crawler, LLM, dashboard or broadcast stack is deployed. |

## Additional Guest Relations prompt register: items 18–36

These headings follow the Guest Relations prompt supplied in this conversation.

| No. | Requirement | Status | Evidence and reason |
|---:|---|---|---|
| 18 | Autonomous guest-relations, interview management and real-time broadcast conversation objective | **NOT COMPLETE** | The department is not operating end-to-end with real guests, invitations, meetings and completed interviews. |
| 19 | Guest discovery and professional research | **NOT COMPLETE** | Discovery/profile adapters and source rules exist, but no live guest profiles have been created or editorially verified. |
| 20 | Guest invitations and relationship management | **NOT COMPLETE** | Invitation preparation, approvals, reply classification and suppression code exist; no real invitation or reply has been processed. |
| 21 | Company email infrastructure | **NOT COMPLETE** | SMTP/IMAP adapters exist, but the newsroom domain, mailboxes, SPF/DKIM/DMARC, server/relay and delivery monitoring are not configured. |
| 22 | Interview scheduling and availability | **NOT COMPLETE** | Scheduling and availability tables/routes exist, but there are no live guest availability agreements or bookings. |
| 23 | Online meeting infrastructure | **NOT COMPLETE** | LiveKit adapter, secure room tokens and browser entry points exist; there is no deployed 234 News LiveKit/TURN service and no two-person real meeting test. |
| 24 | Autonomous AI interviewer and conversational intelligence | **NOT COMPLETE** | There is no streaming speech perception, real-time reasoning, turn management or tested AI interview participant. |
| 25 | Natural conversational presenter behaviour and Nigerian-language speech | **NOT COMPLETE** | The interactive interviewer, speech generation, animation and native-language testing have not been implemented end-to-end. |
| 26 | Live interview and producer preparation packages | **NOT COMPLETE** | Briefing and question-generation foundations exist, but no real interview preparation package has been generated and used for a confirmed guest. |
| 27 | Attendance detection and automatic programme fallback | **NOT COMPLETE** | The automatic no-show fallback SQL function and minute cron are deployed and passed rolled-back synthetic no-show, connected-guest and reconnection-grace tests. The full feature remains incomplete because there are no confirmed real interviews, meeting rooms or actual attendance events. |
| 28 | Interview recording, transcription and archive | **NOT COMPLETE** | Recording is deliberately disabled; there is no consent-gated recording, transcription or completed interview archive. |
| 29 | Integration with the newsroom programme timetable | **NOT COMPLETE** | Programme and interview schema links exist, but no confirmed guest interview has been scheduled against a live programme occurrence. |
| 30 | Guest Relations dashboard | **NOT COMPLETE** | Dashboard code exists, but the live guest and interview views have no real records and the department is not publicly deployed. |
| 31 | Provider-independent technical architecture | **NOT COMPLETE** | Some email and meeting abstractions exist, but provider replacements have not passed end-to-end tests. |
| 32 | Guest and interview database additions | **NOT COMPLETE** | The schema and access controls are live, but guests, invitations, responses, interviews, rooms and fallbacks have zero production records. |
| 33 | Security, privacy, consent and editorial controls | **NOT COMPLETE** | RLS, hashed guest links, short-lived tokens, producer admission, access revocation and fallback audit logging are implemented. The complete controls have not passed a real deployment and real-participant acceptance test. |
| 34 | Phase A/B/C development and acceptance | **NOT COMPLETE** | Phase A is not operating with real contacts/mail; Phase B has no real self-hosted meeting test; Phase C is not implemented. |
| 35 | Guest Relations acceptance tests 1–14 | **NOT COMPLETE** | Unit and API tests cover selected guards and flows, but the complete real-world acceptance suite has not passed. |
| 36 | Fully autonomous media organisation with guests, presenters and broadcast output | **NOT COMPLETE** | The core autonomous newsroom, the public operator application, live editorial clearance, generative AI, presenter and interview capabilities are not all operational together. |

## Current live evidence snapshot

| Area | Live evidence as of 13 December 2026 |
|---|---|
| Programme configuration | 13 active programmes; 7 themes; 12 active desks |
| Research scheduler | 138 programme occurrences; 1,219 research tasks; 668 desk assignments |
| Article and dossier store | 322 articles; 238 stories; 252 evidence rows |
| Story collaboration | 16 candidate rows: 12 pending-review evidence rows and 4 system-rejected candidate rows; no verified story |
| Research briefs | 292 extractive-review-required; 16 awaiting AI model |
| Structured observations | 52 total; 42 from official CBN JSON feeds; 7 manually imported from CBN Communiqué No. 165; 3 article-extracted; 0 verified; 2 CBN feed poll states have succeeded |
| Visual assets | 11 total; 0 reuse-approved; 11 illustrative-only |
| Rundowns | 31 drafts; 213 segments; 0 scripted; 0 approved |
| Programme archive | 37 archive records |
| Guest Relations | 0 guests; 0 invitations; 0 responses; 0 interviews; 0 meeting rooms |
| Hosted functions | `newsroom-worker` version 12; `aes-worker-api` version 1; both active |
| Scheduled jobs | Autonomous newsroom worker and interview-fallback scheduler both active every minute |
| Public application | No public 234 News Vercel dashboard/API deployment verified |

## Live CBN feed boundary

The two source-native CBN feeds are:

- `https://www.cbn.gov.ng/api/GetAllNFEM_Rates` — NFEM daily weighted-average, high, low, closing and simple-average rate series.
- `https://www.cbn.gov.ng/api/GetAllExchangeRatesGRAPH` — CBN currency table; the USD central rate is stored as a distinct metric and is not conflated with NFEM.

The worker polls each feed no more than once per hour. Source dates are stored with date-only precision; a midnight database representation is not presented as a publication clock time. The CBN business-day rate series has a 96-hour freshness window to accommodate normal weekend closure. Records remain unverified until an editor checks the source page, metric label, unit and reference period. The operator API exposes poll state at `GET /api/observation-feeds`.

## Immediate acceptance gates

The six priorities named by the project owner remain **NOT COMPLETE** until all of the following evidence exists:

1. Structured observations from the required primary feeds, with source-native dates/units and editor-verified records.
2. Independent story collaboration with distinct publisher domains, reviewed and accepted only after the underlying event and claims are checked.
3. Generative AI research produced by a configured private model, with validated source-grounded citations and editorial review.
4. Visual assets cleared for reuse and event relevance, with source-page/licence/attribution checks and audit history.
5. Complete timed rundowns with presenter-ready narration, evidence links, approved segments and fallback content.
6. Public, secure operator dashboard/API deployment with production database access, role controls and end-to-end tests.

A database row, a running cron, a candidate, a draft or a successful unit test is not accepted as completion on its own.
