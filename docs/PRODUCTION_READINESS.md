# 234 News production readiness register

Last evidence review: 2026-12-23. This register is an acceptance checklist, not a claim that a feature is complete merely because a table, route, or UI exists.

## Release rule

Do not announce 234 News as a functioning live newsroom until every P0 item is checked with evidence from the deployed production environment. A successful GitHub build is necessary but does not prove that Supabase, the public API, the broadcast player, or editorial operations are connected.

## P0 — launch blockers

- [ ] **Integrate the open work safely.** PR #1 (Guest Relations) and PR #2 (core newsroom integration into the Guest Relations branch) are still open; PR #3 (public live edition) is also open. Reconcile their base/head commits, resolve conflicts, and run combined CI before merging. Do not merge branches merely to clear the queue.
- [ ] **Finish PR #3 validation.** Require Python tests, Deno worker tests, all public-page JavaScript syntax checks, Docker Compose validation, production image build, and application startup/OpenAPI smoke test.
- [ ] **Deploy the FastAPI application over HTTPS.** Choose and document the actual hosting target, health check, restart policy, logs, backups, and rollback.
- [ ] **Use the same production database.** Confirm FastAPI DATABASE_URL points to the same Supabase Postgres project used by the hosted newsroom worker. A local Docker database is not a substitute.
- [ ] **Apply and verify migrations.** Apply the live-event schema migration and all required outstanding migrations in order; record the applied migration versions.
- [ ] **Secure operator access.** Configure a strong NEWSROOM_API_KEY in server secrets, verify unauthenticated operator requests fail, and keep the key out of public HTML, browser storage, logs, and source control.
- [ ] **Prove the live-news gate end to end.** In a production-like test, verify that unapproved, unverified, stale, feed-only, single-publisher, future-dated, and expired evidence cannot appear as live.
- [ ] **Run an editor workflow.** Create a test dossier, attach current source evidence, independently corroborate it, approve it as an editor, declare it ongoing, renew it, end it, and verify the public page changes correctly.
- [ ] **Connect a real broadcast feed.** Configure only an authorised HTTPS player URL after the channel is available. Verify playback on mobile and desktop, with a truthful offline state when disconnected.
- [ ] **Connect event-specific footage.** Verify that an editor can attach footage for the exact event, that the public viewer embeds supported providers or safely links to other HTTPS providers, and that no unrelated video is presented as event footage.
- [ ] **Make current-news monitoring operational.** Demonstrate continuous event detection and rechecking from current source material, with an auditable editor override and automatic expiry. The five-minute editor recheck is a safety timeout, not autonomous event understanding.
- [ ] **Prove the public API and site against production data.** Test /, /news, /article/{id}, /category/{category}, /live/{story_id}, public article/category/live/schedule endpoints and empty/error states against the production database.

## P1 — complete newsroom operation

- [ ] **Restore research synthesis.** The latest findings and briefs in the database were dated 2026-12-17 at the time of review, despite newer ingestion. Diagnose why the hosted worker is saving articles without creating new research findings and briefs.
- [ ] **Verify programme assignments.** The database had 668 assignments across 99 occurrences, with the newest assignment dated 2026-12-10. Confirm current and upcoming occurrences receive active desk assignments and findings.
- [ ] **Complete editorial verification.** Review the 1,243 existing story dossiers; do not bulk-approve them. Verify claims, event time, primary evidence, independent reporting groups, contradictions, and corrections individually.
- [ ] **Complete broadcast rundowns.** Existing rundowns were drafts and their segments still needed research or verification. Require complete scripts, source references, presenter timing, transitions, and editor sign-off.
- [ ] **Complete visual clearance.** Review each candidate's original source page, licence, attribution, event relevance/date, and actual reuse permission. Keep illustrative imagery separate from event-authentic footage.
- [ ] **Resolve source coverage gaps.** Investigate robots-blocked sources, HTTP 403 sources, stale feeds, source ownership, and alternative authorised feeds. Record per-source reliability and last successful retrieval.
- [ ] **Finish structured-data review.** Confirm each observation has a timestamp, source, units, geographic/sector context, reviewer decision, and correction history before broadcast use.
- [ ] **Operationalise guest relations.** Configure trusted public-source discovery and secure email delivery; add individual invitation approval, response handling, consent capture, scheduling, and a tested two-person interview room.
- [ ] **Operationalise interview recording and archives.** Test recording consent, secure storage, transcript provenance, retention, access controls, and replay retrieval.
- [ ] **Test failure recovery.** Exercise worker restart, Redis lock expiry, stale-task recovery, database outage, source timeout, and duplicate ingestion without losing audit history.

## P2 — audience product and quality

- [ ] **Finish latest-news UX.** Test search, category filters, pagination, source links, timestamps, no-result states, and stale-data rejection.
- [ ] **Finish individual report pages.** Show source identity, publication/retrieval timestamps, clear unverified/source-reported labels, original-source links, and correction notices.
- [ ] **Add programme replay archive.** Publish only confirmed broadcasts with rights-cleared media, transcripts, programme metadata, and searchable archive entries.
- [ ] **Add audience notifications.** Implement opt-in email/push/web notifications with rate limits, topic preferences, correction/retraction notices, and unsubscribe controls.
- [ ] **Complete mobile and accessibility testing.** Test common Android/iOS screen sizes, keyboard navigation, contrast, screen readers, reduced motion, and slow connections.
- [ ] **Complete SEO and sharing.** Add canonical URLs, Open Graph metadata, structured data, sitemap, robots policy, and share previews without marking source-reported material as verified.
- [ ] **Complete operational observability.** Add worker freshness, source success rates, queue age, research generation, publication-gate rejections, stream health, and deployment health to the operator dashboard.
- [ ] **Resolve database advisories.** Move extensions out of the public schema where appropriate and add missing foreign-key indexes after reviewing query plans.
- [ ] **Complete security review.** Check RLS, API authentication, rate limits, input validation, dependency vulnerabilities, CORS, CSP, secrets, backups, and incident response.

## Verified implementation present on the feature branch

- Public homepage, latest reports index, category/report routes, live-event viewer, and protected live-event desk.
- Public API for recent source-reported articles, categories, live events, broadcast configuration, and programme schedule.
- Live declaration requires an approved and verified dossier, current full-text evidence, independent reporting groups or eligible primary evidence, event start time, and editor confirmation.
- Live declarations expire after five minutes and are revalidated on public reads.
- Story-link review and visual-rights review are human-audited workflows.
- Rundown readiness preflight, named approve/hold/reject decisions, blocker audit history, and operator controls are implemented on this feature branch; production migration, release and real programme acceptance remain outstanding.
- Existing operator dashboard remains at /operator.

## Evidence required before marking an item complete

For each checklist item, attach: commit/PR, passing test or deployment URL, production configuration evidence (without secrets), sample successful workflow, and failure-path test. A UI, database table, placeholder, draft, or passing unit test alone is not completion.
