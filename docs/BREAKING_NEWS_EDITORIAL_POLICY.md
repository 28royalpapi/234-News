# Breaking-news triage and schedule override

234 News is a rolling newsroom, not a fixed playlist. The programme timetable is a planning aid; it must never prevent urgent public-interest coverage.

## Editorial rule

A recent, credible lead involving a major security incident, abduction, terrorist attack, mass-casualty risk, major disaster, coup or national emergency is sent to the urgent editorial queue. The weekly theme and the currently scheduled programme do not suppress that lead. The duty editor assesses whether to interrupt, shorten or replace the scheduled programme.

## What automation may do

- Continuously collect candidate reports from approved publisher and primary-source feeds.
- Detect high-signal incident language and move a recent candidate to urgent human review.
- Group reports that appear to describe the same event, while preserving each original publisher and URL.
- Show publication time, retrieval time, source identity, source links, corroboration count and conflicting details.
- Alert the duty editor and prepare a clearly labelled provisional briefing.

## What automation must not do

- Treat a keyword match as confirmation that an event happened.
- Automatically publish an unverified claim or name a victim, suspect or casualty figure without reliable evidence.
- Treat several outlets repeating one wire report as independent corroboration.
- Use a weekly theme or programme slot to downgrade a genuine emergency.
- Fabricate images, video, eyewitness accounts, quotations or source links.

## Breaking decision

The triage classifier is intentionally conservative and only proposes `urgent_review`. It requires a known publication timestamp within six hours. A timestamp that is missing, future-dated or older than the window is not labelled breaking by this classifier. A human editor verifies the event, checks independent sources and primary statements, records uncertainty, then explicitly triggers the existing `breaking_news_override` workflow. This keeps schedule interruption fast without making a keyword detector the editor-in-chief.

## Operational acceptance criteria

1. New candidate feeds are checked continuously with per-source health and last-success timestamps.
2. High-impact leads enter urgent review without waiting for the next programme's T-minus research stage.
3. The alert links back to original source pages and exposes publication and retrieval times separately.
4. At least two genuinely independent reporting groups are sought; official primary sources are shown distinctly.
5. An editor can interrupt a scheduled show and preserve the original rundown for audit.
6. Public output remains gated by verification, editorial approval and media-rights clearance.
