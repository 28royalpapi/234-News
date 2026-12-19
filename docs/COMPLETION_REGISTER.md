# 234 News operational completion register

**Audit date:** 19 December 2026  
**Repository:** `28royalpapi/234-News`  
**Backend:** Supabase project `wracxqavqktpqwidwuih`

## How status is assigned

A requirement is marked **COMPLETE** only when its required capability is operational and has supporting implementation or runtime evidence. Otherwise it is **NOT COMPLETE**. A schema, API route, source count, queued task, draft or passing unit test alone does not make an end-to-end newsroom capability complete.

## Latest live completion snapshot — 19 December 2026

This is the current production-state snapshot, superseding older point-in-time counts in the reconstructed register below. Counts were refreshed from the connected 234 News Supabase production project. CI and worker deployment evidence are recorded separately from the live editorial state.

| Priority | Verified live result | Status |
|---|---:|---|
| Independent story collaboration | 60 candidates: 56 pending, 0 accepted, 4 rejected; all 888 stories remain `unverified`. Candidate-filtering safeguards are deployed in `newsroom-worker` v19 and the post-deployment minute-cron run succeeded. The editor review application is not yet publicly deployed and no candidate has been editor-reviewed. | **NOT COMPLETE** |
| AI-generated research | 607 briefs: 591 extractive-review-required, 16 awaiting AI model, 0 AI-generated. No persistent, configured Ollama inference runtime has been verified. | **NOT COMPLETE** |
| Broadcast-cleared visuals | 11 assets; 0 reuse-approved; 0 rights-review records; all 11 illustrative-only. | **NOT COMPLETE** |
| Complete programme rundown | 116 rundowns; 794 segments; 0 segments with narration and 0 approved rundowns. | **NOT COMPLETE** |
| Public operator dashboard | Application and operator API exist in the repository; no public hosted 234 News dashboard/API deployment has been verified. | **NOT COMPLETE** |
| Structured source observations | 137 observations; 0 editor-verified. NUPRC inserted 24 observations from 3 monthly records; NBS inserted 20 from 20 records. CBN feeds remain configured and last polled without errors, but inserted 0 new observations on their latest polls. | **NOT COMPLETE** |
| Guest Relations | 0 guest profiles, 0 invitations, 0 responses and 0 interviews; no live mail or meeting service has been verified. | **NOT COMPLETE** |

Additional live counts: 1,353 articles and 945 evidence rows. No story has been automatically verified, no visual has been automatically cleared, and no rundown has been automatically approved.

### Latest story-collaboration engineering — worker deployed, editor workflow awaiting public deployment, 19 December 2026

The worker now applies a shared reporting-identity rule when considering candidate links. It groups reports by registered source ID, normalized publisher label, visible/original publisher host, syndication fingerprint and full-text hash. It rejects feed summaries, short pages and navigation/homepage URLs from the candidate queue. These controls are deployed in the production `newsroom-worker` Edge Function, **version 19 (ACTIVE)**. The minute cron remains active and a scheduled run after the deployment succeeded at 21:27 UTC on 19 December 2026.

The repository's editor-review API and dashboard changes enforce explicit acknowledgement that supporting/primary reporting has been checked for copying or syndication; incomplete articles cannot be corroboration; only registered primary institutions/regulators can be assigned the primary role; and unresolved contradictions block corroboration and editorial approval. The complete branch CI passed for commit `e620671ac9d910a9c07ecea4da696f0b2ef780d9` in [GitHub Actions run 50541301939](https://github.com/28royalpapi/234-News/actions/runs/50541301939), including Deno worker checks/tests, Python tests, dashboard JavaScript checks, Docker Compose, production image build, and application startup/OpenAPI checks.

**What remains:** the FastAPI editor workflow is not yet deployed to a secure public host, so the 56 pending production candidates have not been processed through the editor interface. All 888 stories remain unverified. Production worker deployment is not the same as a complete, end-to-end newsroom editorial workflow.

### Work order and closure tests

1. **Independent story collaboration:** deploy the secure editor workflow, review genuine candidate pairs, and demonstrate that accepted independent evidence changes story status correctly without automatic editorial approval. Close only when the production queue, audit history and editor interface are verified together.
2. **AI-generated research:** provide a reachable, persistent self-hosted inference runtime; generate real cited desk briefs from retrieved full-text evidence; validate source IDs and editorial review; demonstrate successful generation in the live system.
3. **Broadcast-cleared visuals:** source event-specific images, retain creator/licence/attribution provenance, complete rights review, and verify that the API/dashboard blocks use until approved. Illustrative art must never be represented as event evidence.
4. **Complete programme rundown:** produce a timed rundown with narration for every required segment, source-linked factual claims, appropriate cleared visuals and transitions; pass editorial preflight; demonstrate an approved production-ready rundown. Studio/transmission readiness remains a separate final check.
5. **Public operator dashboard:** deploy the FastAPI application behind HTTPS and operator authentication, connect it securely to the production database, and verify operator workflows against the live backend. This hosting work is also a dependency for closing the editor-review stages above.
6. **Structured source observations:** expand the official Nigerian primary-source feeds and complete human source/metric/unit/period review; demonstrate the audit history and verified status on actual records.
7. **Guest Relations and remaining newsroom scope:** configure real mail and meeting infrastructure, then exercise discovery, invitation, consent, scheduling, attendance and interview workflows with test accounts. Continue closing the outstanding source coverage, crawler, verification, archive and broadcast-production requirements in this register.

**Branch status:** latest reviewed code is in the open PR at `feat/guest-relations-foundation`, head `e620671ac9d910a9c07ecea4da696f0b2ef780d9`. The PR remains open and unmerged. The worker-side candidate-filtering changes are deployed; the FastAPI dashboard/editor workflow has not been deployed. No candidate, observation, visual or rundown has been automatically editorially approved.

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

## Historical live evidence snapshot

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
| Hosted functions | `newsroom-worker` version 15; `aes-worker-api` version 1; both active |
| Scheduled jobs | Autonomous newsroom worker and interview-fallback scheduler both active every minute |
| Public application | No public 234 News Vercel dashboard/API deployment verified |

## Live CBN feed boundary

The two source-native CBN feeds are:

- `https://www.cbn.gov.ng/api/GetAllNFEM_Rates` — NFEM daily weighted-average, high, low, closing and simple-average rate series.
- `https://www.cbn.gov.ng/api/GetAllExchangeRatesGRAPH` — CBN currency table; the USD central rate is stored as a distinct metric and is not conflated with NFEM.

The worker polls each feed no more than once per hour. Source dates are stored with date-only precision; a midnight database representation is not presented as a publication clock time. The CBN business-day rate series has a 96-hour freshness window to accommodate normal weekend closure. Records remain unverified until an editor checks the source page, metric label, unit and reference period. The operator API exposes poll state at `GET /api/observation-feeds`.

## Verified operational update — 18 December 2026

This section supersedes the 13 December counts and status snapshot above. Counts were queried from the connected production Supabase project on 18 December 2026. A production worker run immediately after the fix also confirmed that the affected article completed its story-link and structured-observation backfill with zero failures.

| Area | Verified live state on 18 December 2026 | Acceptance status |
|---|---|---|
| Programme configuration | 13 programmes, 91 programme slots, 7 themes and 12 research desks. | **Operational foundation** |
| Source registry | 24 active sources. | **NOT COMPLETE** — registry presence is not proof that every target source is retrieved reliably. |
| Articles and dossiers | 1,009 articles, 653 stories and 687 evidence records. All 653 stories remain unverified. | **NOT COMPLETE** — editorial verification/approval is still required. |
| Structured source observation | 86 observations, 2 configured feed states (CBN NFEM and CBN exchange-rate feeds), 0 editor-verified observations and 0 observation-review audit rows. | **NOT COMPLETE** — required primary feeds beyond CBN and editorial verification are outstanding. |
| Independent story collaboration | 37 candidates: 33 pending editorial review and 4 rejected; no accepted candidates. | **NOT COMPLETE** — candidates are not corroboration until the underlying event, claims, publication dates and publisher independence are checked. |
| AI-generated research | 607 briefs: 591 extractive-review-required and 16 awaiting an AI model; 28,604 research findings. | **NOT COMPLETE** — extractive digests are not generative research, and the hosted private model is not configured. |
| Broadcast-cleared visual assets | 11 assets: 3 marked public-domain and 8 CC BY-SA; all 11 remain illustrative-only and reuse-unapproved; 0 rights-review audit rows. | **NOT COMPLETE** — no asset is cleared for broadcast reuse. |
| Programme rundowns | 96 rundowns, all draft-needs-editorial-content; 658 segments and 0 segments containing presenter narration. Average recorded rundown shortage is approximately 38.3 minutes. | **NOT COMPLETE** — no presenter-ready, fully timed and approved rundown has been demonstrated. |
| Archive | 103 programme archive records. | **Operational records exist** — this does not prove that the upstream rundown and broadcast-clearance gates are satisfied. |
| Operator dashboard/API | Dashboard and API code exist in the repository, but no public hosted deployment connected to this repository was verified. | **NOT COMPLETE** — production hosting, secure access and end-to-end public operator tests remain. |
| Guest Relations | 0 guests, 0 invitations, 0 responses, 0 interviews and 0 meeting rooms. | **NOT COMPLETE** — feature code and schema are foundations only; real outreach and meetings have not been tested. |
| Worker | newsroom-worker production Edge Function version 15; minute scheduler remains active. Latest run on 18 December 2026 was healthy. | **Worker operational** — this does not mean the full newsroom is complete. |

### Production worker defect fixed and verified

The worker repeatedly failed while creating a candidate-link evidence excerpt from a Punch article. The article contained the supplementary Unicode character 📲 exactly across the 4,000-code-unit truncation boundary. JavaScript String.slice(0, 4000) split its UTF-16 surrogate pair, producing an invalid JSON request rejected by PostgREST with PGRST102.

The fix adds truncateCodePoints, which truncates by Unicode code point, and uses it for story-link evidence excerpts and research-context excerpts. A regression test reproduces the emoji-at-boundary case and asserts that the resulting string contains the complete character.

The fix is deployed in production worker version 15. The scheduled run at 18 December 2026 09:24 UTC processed the previously failing article with:
- 1 article checked;
- 1 story-link check completed;
- 1 structured-observation check completed;
- 0 backfill failures.

The article's story_link_checked_at and structured_observations_processed_at timestamps were then populated. The following scheduled run at 09:25 UTC was also healthy. The worker is not stuck on that article now.

The same code change and regression test are committed to feat/guest-relations-foundation. This branch is the head of PR #1; it has not been merged into main. The latest GitHub Actions CI run at the time of this update was queued, not passed. The separate NUPRC publication-date validation correction is also in that PR branch and remains subject to CI.

### Current six-priority decision

The six project-owner priorities remain **NOT COMPLETE**:

1. **Structured source observation:** CBN feeds produce observations, but source coverage and editorial verification are insufficient.
2. **Independent story collaboration:** candidate detection/review queue exists, but no candidate has been accepted and no story is verified.
3. **AI-generated research:** the current majority of briefs are extractive digests; a configured private generative model and source-grounded validation remain.
4. **Broadcast-cleared visuals:** all saved assets are illustrative-only and reuse-unapproved.
5. **Complete programme rundown:** all 96 records remain drafts and all 658 narration fields are empty.
6. **Public operator dashboard:** code exists, but no public hosted deployment is verified.

Guest Relations remains a separate incomplete department foundation. The AI faces, voice/language work and autonomous live interviewer are not the only remaining tasks; the six newsroom priorities above and real Guest Relations Phase A/B acceptance tests are still substantive blockers.

## Immediate acceptance gates

The six priorities named by the project owner remain **NOT COMPLETE** until all of the following evidence exists:

1. Structured observations from the required primary feeds, with source-native dates/units and editor-verified records.
2. Independent story collaboration with distinct publisher domains, reviewed and accepted only after the underlying event and claims are checked.
3. Generative AI research produced by a configured private model, with validated source-grounded citations and editorial review.
4. Visual assets cleared for reuse and event relevance, with source-page/licence/attribution checks and audit history.
5. Complete timed rundowns with presenter-ready narration, evidence links, approved segments and fallback content.
6. Public, secure operator dashboard/API deployment with production database access, role controls and end-to-end tests.

A database row, a running cron, a candidate, a draft or a successful unit test is not accepted as completion on its own.


## Verified engineering update — 19 December 2026

The following live counts were queried from the connected production Supabase project on 19 December 2026. They supersede the 18 December count snapshot above, but do not change the acceptance decision for the six priorities.

| Area | Live count on 19 December 2026 | Acceptance status |
|---|---:|---|
| Articles | 1,269 | Retrieval/quality still requires full coverage checks. |
| Stories | 830 | **NOT COMPLETE** — verification and editorial approval remain outstanding. |
| Evidence | 880 | Evidence existence does not establish claim verification. |
| Structured observations | 93 | **NOT COMPLETE** — 0 editor-verified observations. |
| Story-link candidates | 53 | **NOT COMPLETE** — candidate links are not accepted corroboration. |
| Rundowns | 111 | **NOT COMPLETE** — draft/narration/approval checks still required. |
| Guests | 0 | **NOT COMPLETE** — no real guest workflow has been exercised. |

### NUPRC official workbook ingestion correction

The official live NUPRC report catalogue was retrieved on 19 December 2026. Its published 2026 Rig Disposition Report page exposes two XLSX documents with the same publication date:

- A detailed monthly workbook titled “2026 Rig Disposition Report” (345,357 bytes), with three month-named sheets and a wide operational layout.
- A compact workbook titled “2026 Rig Disposition Statistics” (11,383 bytes), with a reconciled 3-month summary table.

The worker had been selecting the first workbook when publication dates tied, then applying a parser designed for the compact summary table. The live feed state confirmed the resulting failure: “NUPRC rig-disposition workbook is missing its Month / Active headers.” This was a real production feed failure, not merely a unit-test issue.

Changes committed to `feat/guest-relations-foundation`:
- Prefer the official “Statistics” workbook when report publication dates tie.
- Recognise both the compact NUPRC grouped-header arrangement and the older two-row fixture arrangement.
- Preserve strict expected-column validation and per-month reconciliation of rig and vessel totals.
- Update the main regression fixture to match the actual official compact workbook layout; retain the separate text-month test for the alternate header arrangement.
- Harden date parsing for Date-like objects, Excel serial dates and ISO dates/timestamps, while rejecting impossible calendar dates.

The actual official compact XLSX was retrieved and inspected. Its first rows are the source layout represented in the revised regression fixture. The detailed workbook was also inspected and confirmed to have a different, wide, three-sheet layout; the worker now deliberately prefers the compact statistics file rather than silently mis-parsing that detailed workbook.

**CI status:** the latest PR-head workflow run for commit `e49f572801155b0902c94d675417b5cc4887ca96` was in progress at the time of this register update. The preceding run exposed a failing NUPRC test (31 passed, 1 failed); the fix above has not yet been declared green. The NUPRC production feed has not yet been confirmed successful after the new code, because the change is on the PR branch and has not been deployed to the live Edge Function.

### Acceptance decision remains unchanged

Structured source observation remains **NOT COMPLETE** until the NUPRC feed succeeds in production, additional required primary feeds are operational, and observations receive editorial verification. The other five owner priorities remain **NOT COMPLETE** under the existing gates.


## Verified production milestone — 19 December 2026 (14:27 UTC)

This update supersedes the earlier 19 December NUPRC status above.

### Full repository CI

The complete GitHub Actions workflow passed for commit `9583cc47219054ffd13a6f688b410eceafbd7359` (run 630):

- Deno type-check and all newsroom-worker core tests: **PASS**.
- Python unit tests: **PASS**.
- Dashboard JavaScript checks: **PASS**.
- Docker Compose validation: **PASS**.
- Production Docker container build: **PASS**.
- Application startup, database seeding and OpenAPI smoke checks: **PASS**.

The test exposed and corrected two additional defects before it passed: the operator observation-feed endpoint used PostgreSQL-only raw SQL against the SQLite test database, and the XLSX runtime did not export `XLSX.SSF` despite the previous local type declaration. The endpoint now uses SQLAlchemy models, and Excel serial month dates are converted explicitly.

CI run: https://github.com/28royalpapi/234-News/actions/runs/50498409039

### Production worker deployment

After the full CI pass, the corrected `newsroom-worker` was deployed to the connected production Supabase project `wracxqavqktpqwidwuih`.

- Deployed Edge Function: `newsroom-worker`
- Production version: **17**
- Runtime status: **ACTIVE**
- Existing JWT verification setting preserved.
- The deployed source includes the NUPRC workbook selection correction, grouped-header parser, Excel serial-date conversion and failed-feed retry policy.

### NUPRC structured observation feed: first successful production ingest

The scheduled worker run at **19 December 2026 14:27:02 UTC** completed at 14:27:04 UTC with:

| Worker metric | Result |
|---|---:|
| Status | **healthy** |
| Structured feeds checked | 1 |
| Structured observations created | **24** |
| Structured feed errors | 0 |
| Article backfill failures | 0 |

The NUPRC feed-state row now records:
- Feed key: `nuprc_rig_disposition_monthly`
- Last successful retrieval: 19 December 2026 14:27:04 UTC
- Published source document date: 10 April 2026
- Reporting periods received: January, February and March 2026
- Source months received: 3
- Observation rows inserted: 24
- Last error: none
- Normal poll interval after success: 1,440 minutes (24 hours); a failed run is now retried hourly.

The 24 observations contain eight metrics for each of the three months: active, standby, stacked, moving and total rigs, plus active, non-active and total vessels. Each month’s rig and vessel totals reconcile. The observations link to the official NUPRC statistics workbook:
`https://www.nuprc.gov.ng/api/files/nuprc_reports/RIG_DISPOSITION_STATISTICS_JAN_TO_MAR_2026_3c90bc87b7e1a1160075f0d9.xlsx`

**Important data-quality boundary:** this is a successful historical-data ingest, not a fresh December 2026 operational statistic. The workbook’s reporting periods end in March 2026 and its publication date is 10 April 2026; the observations are consequently classified **stale**. All 24 rows remain `verified_at = null` pending editorial review. The worker is not allowed to turn retrieved data into verified newsroom facts automatically.

### Updated production counts — 19 December 2026

Queried after the successful NUPRC ingestion:

| Area | Live records |
|---|---:|
| Articles | 1,271 |
| Stories | 832 |
| Evidence | 882 |
| Structured source observations | **117** |
| Editor-verified observations | **0** |
| Story-link candidates | 53 |
| Guest profiles | 0 |
| Rundowns | 111 |

The NUPRC feed is now an operational primary-source ingestion path. Structured source observation as a whole remains **NOT COMPLETE**: required primary-source coverage beyond the currently configured CBN and NUPRC feeds is still missing, the latest NUPRC reporting period is stale, and no observations have passed the editorial verification workflow.

### Six-priority acceptance status

The 19 December NUPRC success does **not** change the overall completion decision:

1. **Structured source observation — NOT COMPLETE.** CBN and NUPRC ingestion paths are operational, but more required Nigerian primary data feeds, fresh reporting periods and editor-verified records are needed.
2. **Independent story collaboration — NOT COMPLETE.** The 53 candidate links still need review; candidate matching alone is not independent corroboration.
3. **AI-generated research — NOT COMPLETE.** Extractive briefs remain distinct from source-grounded generative research using a configured private model.
4. **Broadcast-cleared visuals — NOT COMPLETE.** No asset is yet confirmed rights-cleared and editorially approved for broadcast.
5. **Complete programme rundown — NOT COMPLETE.** Drafts without presenter narration and approved timed segments do not satisfy the broadcast-ready acceptance gate.
6. **Public operator dashboard — NOT COMPLETE.** The endpoint and dashboard code are tested, but a secure public production deployment is not yet verified.

The Guest Relations Phase A/B/C real-world acceptance programme also remains incomplete. Passing CI validates the repository checks; it does not demonstrate actual guest outreach, mail delivery, two-person LiveKit meetings, consented recording or a working AI interviewer.


## Verified NBS CPI production milestone — 19 December 2026

This update supersedes the earlier NBS branch-only status. The source parser passed CI, the full application/container workflow passed, and the new NBS feed has successfully run in the production Supabase Edge Function.

### Full CI for NBS integration

GitHub Actions run 634 passed for commit `a5827c83dcc9d9e9576b18f6fa950bc30d5ccfe3`:

- Deno type-check and all worker-core tests: **PASS**, including NBS release-title parsing, the ZIP/XLSX parser, expected metrics, source date, correct CPI index units, and invalid-layout/date rejection.
- Python unit tests: **PASS**.
- Dashboard JavaScript: **PASS**.
- Docker Compose: **PASS**.
- Production Docker image build: **PASS**.
- Application startup, database seeding and OpenAPI smoke checks: **PASS**.

CI run: https://github.com/28royalpapi/234-News/actions/runs/50499653841

### Official NBS source and production ingest

The NBS source registry already contains an active primary institution named **National Bureau of Statistics**. The worker now reads its CPI metadata export:

`https://microdata.nigerianstat.gov.ng/index.php/metadata/export/154/json`

The metadata is checked for the official dataset identifier `NGA-NBS-CPI`; the selected resource must be a dated CPI report ZIP, and both metadata and download redirects are constrained to the official `microdata.nigerianstat.gov.ng` host. The ZIP must contain one unambiguous CPI workbook with the national `Table1` sheet and the expected labelled columns.

The downloaded November 2026 workbook was inspected before implementation. Its national Table1 uses the 2024=100 base and provides 20 measures across:
- All-items CPI and headline inflation;
- All items less farm produce;
- Food CPI and food inflation;
- Core CPI and core inflation.

The parser preserves the reporting period from the workbook year/month columns, checks the Excel date serial against that period, uses the catalogue publication date, and distinguishes index points from percentage measures. It does not derive facts from a secondary news article.

Production deployment:
- Edge Function: `newsroom-worker`
- Version: **18**
- Status: **ACTIVE**
- Existing JWT verification setting preserved.

The first scheduled production run after deployment completed at **19 December 2026 14:40:08 UTC**:

| Worker metric | Result |
|---|---:|
| Status | **healthy** |
| Structured feeds checked | 1 |
| NBS observations inserted | **20** |
| Structured feed errors | 0 |
| Article backfill failures | 0 |

The feed-state row records:
- Feed key: `nbs_cpi_monthly`
- Successful retrieval: 19 December 2026 14:40:08 UTC
- Latest reporting period: **2026-11**
- Publication date: **15 December 2026**
- Metric rows received/inserted: **20**
- Poll interval after success: **1,440 minutes (24 hours)**
- Last error: none

The 20 stored observations cover the November 2026 national CPI/index and inflation measures. Source values include headline year-on-year inflation of **13.920978%**, food inflation of **17.944598%**, core inflation of **11.485169%**, and all-items CPI of **148.628321 index points (2024=100)**. These values were read from the actual NBS workbook, not inferred from news summaries.

Official release bundle:
`https://microdata.nigerianstat.gov.ng/index.php/catalog/154/download/1446/CPI_NOVEMBER%202026.zip`

**Editorial boundary:** all 20 records have `verified_at = null`. Their freshness classification is `recent_as_of_source_timestamp`, because the source report was published on 15 December 2026. “Recent” means recent relative to the NBS publication date; it does not mean editor-verified or independently corroborated.

### Updated observation coverage — after NBS production ingest

| Official primary-source feed | Live production state | Records inserted by the first successful ingest |
|---|---|---:|
| CBN NFEM daily | Successful; source date 18 December 2026 | Existing feed |
| CBN exchange-rate series | Successful; source date 18 December 2026 | Existing feed |
| NUPRC rig-disposition statistics | Successful; source periods January–March 2026; latest period is historical/stale | 24 |
| NBS national CPI | Successful; November 2026, published 15 December 2026 | 20 |

The production observations table now contains **137 records**, with **0 editor-verified records**. This is a real expansion of primary-source observation coverage, but structured source observation remains **NOT COMPLETE**: more required primary data feeds must be integrated, the historical NUPRC series is stale, and all observations still require the editor verification workflow.

### Six-priority acceptance decision

1. **Structured source observation — NOT COMPLETE.** CBN, NUPRC and NBS ingestion paths are now operating, but required primary feeds remain outstanding and 0 observations have editor verification.
2. **Independent story collaboration — NOT COMPLETE.** Story-link candidate matching and review exist, but candidate links are not accepted corroboration. Editors must compare the underlying event, claims, dates and publisher independence.
3. **AI-generated research — NOT COMPLETE.** Extractive briefs remain distinct from source-grounded generative research using a configured private model.
4. **Broadcast-cleared visuals — NOT COMPLETE.** Stored assets still require rights and event-relevance approval before broadcast use.
5. **Complete programme rundown — NOT COMPLETE.** Drafts without presenter narration, complete timings and approvals do not meet the broadcast-ready gate.
6. **Public operator dashboard — NOT COMPLETE.** Dashboard/API code and CI checks exist, but a secure public production deployment is not verified.

Guest Relations real-world acceptance remains separate and incomplete. CI and the NBS ingestion success do not demonstrate real guest outreach, email delivery, two-person interviews, consented recording or an AI interviewer.


## Verified progress update — 19 December 2026 (continued)

### Structured observation feeds: production results

A fresh production query of `source_observation_feed_state` on 19 December 2026 confirms:

| Official feed | Source records received | Structured observations inserted | Last feed error |
|---|---:|---:|---|
| NUPRC rig disposition statistics | 3 monthly rows | 24 metric observations | None |
| NBS CPI monthly | 20 metric rows | 20 observations | None |
| CBN NFEM daily | 514 source records | 0 new observations in the latest poll | None |
| CBN central exchange rates | 240 source records | 0 new observations in the latest poll | None |

The NUPRC feed has a non-null `last_success_at`; the previously recorded header-layout error is cleared. The NBS feed has a non-null `last_success_at` and inserted 20 observations. These are production ingestion results, not test-fixture-only results.

The live observation table contained 137 records at the latest count, with 0 editor-verified. The count includes older manually extracted/publisher-derived records as well as the new NBS and NUPRC records. Production ingestion is now broader, but editorial verification remains a hard outstanding gate.

### Observation review queue capacity/performance correction

The operator dashboard previously requested only the newest 100 observations even though the API supports up to 500. With 137 live observations, at least 37 could not appear in the review queue. The endpoint also performed an additional source lookup for every observation (N+1 database queries).

Changes committed to the feature branch:
- The dashboard now requests up to 500 observations.
- The API now defaults to 250 and still caps requests at 500.
- The API joins source metadata in the same database query rather than issuing one source query per observation.
- No observation was automatically marked verified; editorial checks remain a human action.

**CI:** the latest CI run that passed all steps was run 50499653841 for commit `a5827c83dcc9d9e9576b18f6fa950bc30d5ccfe3`. A new CI run is required to validate the subsequent observation-queue optimization; it is not yet declared passed.

### Acceptance decision

Structured source observation is **NOT COMPLETE**. NUPRC and NBS ingestion are now live, but primary-source coverage is still limited and all 137 observations remain unverified. The dashboard queue optimization improves access to the review workload; it does not substitute for editors checking source pages, metrics, units and periods.


## Story-link independence and editorial review hardening — 19 December 2026

- The reporting-group comparison now keeps both the URL-derived syndication fingerprint and the full-text content hash. Identical full-text reports cannot become independent merely because they appear under different article URLs or publisher domains.
- The grouping check now also recognises the preserved original-publisher hostname, alongside the registered source and visible publisher hosts.
- The story-link review API returns the supporting/primary reports already attached to each dossier, including publisher host, article title, evidence role, and whether the proposed report shares a known reporting group.
- The review card now presents those existing reports beside the proposed article. Supporting and primary links require an explicit editor acknowledgement that the original article was checked for copied/syndicated reporting; the API enforces the acknowledgement too.
- This change does not approve any production candidates. Live review queue at the time of the change: 49 pending candidates and 4 rejected candidates. Editorial review remains outstanding.
- Regression coverage added for same-text copies across different domains, original-publisher provenance, and the editor acknowledgement rule. CI for this new commit remains to be observed before describing it as passed.


## AI research source deduplication and review audit — 19 December 2026

- The AI research evidence selector now compares both URL-derived syndication fingerprints and full-text content hashes. It retains the highest-ranked report and prevents a copied article under a different URL from entering the same brief as a second independent source.
- Aliases from skipped copies are retained during selection so a transitive syndicated copy cannot re-enter the evidence set through a second fingerprint.
- Editorial acceptance of supporting/primary story-link evidence now records the explicit original-reporting acknowledgement in the editorial decision audit reason, not only in the request payload.
- Regression test added for different URL fingerprints with identical content and transitive syndicated aliases.
- Refreshed production queue snapshot: 54 story-link candidates, 50 pending review and 4 rejected. No candidates were automatically approved.


## Shared source deduplication for research and rundowns — 19 December 2026

- Moved the dual-fingerprint deduplication into a shared service helper used by both AI research evidence selection and programme rundown candidate selection.
- Both workflows now collapse identical full-text copies even when URL-derived syndication fingerprints differ, and retain aliases from skipped duplicates to prevent transitive copies from reappearing.
- The shared selector preserves the ordering already chosen by each workflow: source-authority ranking for research briefs and relevance ranking for rundown leads.
- Regression coverage added for both fingerprints and transitive duplicate aliases. Existing editorial verification remains separately protected by publisher/source grouping and the editor acknowledgement rule.


## Structured observation review queue improvements — 19 December 2026

- The observation review API now returns the registered-source URL match, normalized publisher host, latest review decision and note, reviewer and timestamp, and the total audit-history count using one additional batched audit query.
- Secondary-source corroboration choices now exclude matching observations from the same publisher hostname and any observation whose URL does not match its registered source; this avoids offering selections the backend would reject.
- The dashboard disables verification when the value is non-numeric, the unit or reference period is missing, the source URL fails its registry-domain check, or an independent corroborator is required but none is available.
- Corrected the period-check wording: a populated reference period is required; editors cannot tick a box to bypass a missing period.
- Added on-demand display of the existing source/metric/unit/period review audit history. No observations are auto-verified.


## Wikimedia rights metadata and public-domain review correction — 19 December 2026

- The Commons parser no longer stores the literal boolean values "true" or "false" as attribution instructions. It converts them into clear editor-facing notes that identify whether attribution is indicated as required, the creator credit, and the need to confirm the exact file-page wording.
- A public-domain Commons result without a separate licence URL can now proceed to the human review form only when the saved source page is an HTTPS Wikimedia Commons File page. The reviewer must still check the file page and complete all five rights/relevance checks. A generic source page without a licence URL remains blocked.
- The visual review card now displays attribution guidance and links to the Commons rights page when a standalone licence URL is unavailable.
- The change does not approve any asset or change its illustrative-only status. Production still has 11 illustrative candidates, zero cleared for reuse, and zero recorded rights reviews.


## Rundown editorial approval and content-readiness gate — 19 December 2026

- Added the `rundown_editorial_reviews` audit table and SQL migration `20261219160000_rundown_editorial_reviews.sql`. The review records the editor, decision, five confirmations, notes, and a snapshot of readiness blockers.
- New preflight checks the exact programme duration, full narration at each segment's target word count, transition instructions, full-text article evidence from corroborated/primary-confirmed stories, visuals with completed five-point rights approval that are event-specific (not illustrative-only), and confirmed guest booking, consent and technical readiness for interview segments.
- Dashboard now exposes a readiness check, blocker list, and editor approval/hold controls. The API independently enforces all checks; UI confirmations alone cannot approve a rundown.
- Successful approval is recorded as `editorially_approved`; the endpoint still reports `broadcast_ready: false` because studio/transmission readiness is separate. Editing an approved segment returns the rundown to draft while preserving the prior review.
- This adds a gate, not finished scripts. Production still has 112 drafts/768 segments, no non-empty narration, no cleared event-specific visuals, and zero guests/interviews. No rundowns were approved automatically.


## Guest Relations opt-out, bounce handling and send concurrency — 19 December 2026

- Guest replies classified as unsubscribe or hard bounce are now recorded as automatically actioned and are not left in the human-response queue after suppression.
- Unsubscribe creates a guest-level do-not-contact record and deactivates all saved contact methods. Hard bounce creates a contact-hash-only suppression record and deactivates only the failed address, leaving other independently sourced contact routes available.
- Manual editorial reclassification supports unsubscribe and bounce too, applying the same suppression controls instead of allowing those replies to be mapped to an ordinary interested/awaiting-response state.
- Invitation sending now locks the invitation, guest and contact rows in PostgreSQL before rechecking status, do-not-contact state and the 30-day contact-frequency limit. This serialises competing sends so repeat approval requests cannot send the same invitation twice and concurrent invitations for the same guest re-check the frequency cap.
- Suppression remains immediate, and SMTP acceptance is still not reported as confirmed recipient delivery. These controls are branch-only; no invitations have been sent.


- Follow-up polish: the mailbox ingestion response now accurately reports the automatic suppression result (rather than saying every reply still needs human review). The operator dashboard clearly distinguishes automatic opt-outs and hard bounces, and editors can manually reclassify an ambiguous reply as do-not-contact or bounced address.


## SMTP send-outcome reconciliation — 19 December 2026

- Invitation approval now durably claims the send by moving the record to the existing `queued` state and committing before the SMTP call. Concurrent requests and application restarts therefore cannot blindly send the same invitation again.
- If SMTP returns an error or the process cannot record the final result, the invitation remains in `queued` and automatic retry is blocked. The dashboard labels this as an uncertain send outcome.
- Added an editor-only reconciliation endpoint and UI. The editor must check the sent mailbox or provider logs and record a note before confirming sent or confirming not sent. Only the latter returns it to `approved_for_sending` for a controlled retry.
- A reconciled sent record still reports recipient delivery as unconfirmed. SMTP cannot guarantee exactly-once delivery; this design chooses a manual review over an unsafe automatic resend.
- No invitations were sent during this change.


- Active/uncertain state refinement: the database now separates an active `sending` attempt from `send_uncertain`. Operators cannot reconcile an active send; a crashed `sending` record becomes eligible only after ten minutes with no recorded outcome. SMTP credentials are checked before a send claim is committed.
- Migration `20261219171000_guest_invitation_send_uncertain.sql` extends the invitation status constraint for these states.
