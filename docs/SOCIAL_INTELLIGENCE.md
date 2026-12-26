# 234 News — social intelligence and publisher monitoring

## Purpose

The Social Intelligence Agent observes public output from selected Nigerian media organisations and produces aggregate observations for original 234 News planning:
- topic mix (politics, security, economy, health, education, sports, technology, international affairs and climate);
- content formats (text, article link, image or video);
- broad presentation hooks (breaking label, live label, interview, explainer, quote-led, question-led);
- public publishing times in Africa/Lagos time where timestamps are provided;
- public engagement counts where the source exposes them;
- source links for human inspection.

It does not copy post text, download or reuse another publisher's artwork/video, imitate another outlet's brand, verify claims or publish anything. The result explicitly records `read_only=true`, `posting_performed=false` and `copied_post_text=false`.

## Initial reference account list

The initial monitoring list contains:
- NTA Network on X: `@NTANewsNow`.
- NTA News24 on X: `@NTA_NEWS24` (a separate News24 account, not the NTA Network account).
- ARISE News on X: `@ARISEtv`
- NTA News24 on Instagram (`@nta.news24`), Facebook (`Ntanews24hub`) and YouTube (`@NTANews24HUB2`).
- ARISE News on Instagram (`@arisenewsofficial`), Facebook (`AriseTVNews`) and YouTube (`@AriseNewsChannel`).

These reference handles were cross-checked against NTA News24's published contact directory, NTA Network's X profile, and ARISE's own public profile material. They are monitoring references, not an endorsement of their reporting. Reconfirm account ownership and accuracy before enabling monitoring. NTA's News24 accounts are distinct from the broader NTA Network account.

The Facebook adapter currently uses search, because Agent Reach's Facebook connector is not a reliable feed-history source. The YouTube adapter uses search and filters returned items by the outlet/channel identity where available. Instagram and X collection use account-specific read actions. Each platform is best-effort and may return a partial result.

## Agent Reach

The project uses the official open-source Agent Reach CLI from:
`https://github.com/Panniantong/Agent-Reach`

Agent Reach is an optional read-only research adapter, not a social publisher. It does not create posts, like, comment or send DMs. Its README describes X/Twitter, Facebook and Instagram support as experimental; some channels require the operator to sign in through the dedicated local browser.

**Important installer note:** the package named `agent-reach` on PyPI is a different project. Use the official GitHub Release ZIP, not `pip install agent-reach`:

```bash
uv tool install https://github.com/Panniantong/Agent-Reach/releases/latest/download/agent-reach.zip
agent-reach version
agent-reach setup
agent-reach doctor
```

Add only the channels that have been reviewed and are needed:

```bash
agent-reach add twitter
agent-reach add instagram
agent-reach add facebook
agent-reach add youtube
```

The CLI and browser login must be configured by an authorised operator on the persistent worker host. Do not ask for a personal password in the newsroom chat, and do not automate platform login or bypass verification. Use a dedicated 234 News monitoring browser profile where the provider requires it. You can leave experimental channels uninstalled and the digest will report partial collection failures.

## Enable the optional monitor

Set these server-side variables only after reviewing the account list and installing the official CLI:

```dotenv
SOCIAL_INTELLIGENCE_ENABLED=true
AGENT_REACH_CLI=agent-reach
SOCIAL_INTELLIGENCE_LOOKBACK_HOURS=48
SOCIAL_INTELLIGENCE_LIMIT_PER_ACCOUNT=12
AGENT_REACH_TIMEOUT_SECONDS=60
```

When enabled, the FastAPI scheduler queues a digest every six hours. An operator can also request a digest through:
- `GET /api/orchestration/social-intelligence/readiness`
- `POST /api/orchestration/social-intelligence/refresh?requested_by=<editor>&lookback_hours=48&limit_per_account=12`

The endpoint is operator-authenticated. The CLI is launched with an allow-listed channel/action and argument list (no shell), and each call has a bounded timeout. The feature is disabled by default and will not attempt login or post on any platform.

## Using the observations

The report is a research hint, not a content instruction. The newsroom can use it to decide:
- whether a story suits a live explainer, interview clip, short vertical video or article card;
- when an audience is most active according to observed public timestamps;
- which topics competitors are covering and which verified angles remain underreported;
- whether 234 News should produce an original video briefing or a deeper article.

The content-production model must still use 234 News' own source evidence and approved editorial rundown. Similarity to a competitor's headline or graphic is not an acceptance criterion. Never make 234 News appear to be NTA, ARISE or another organisation.

## Publishing remains separate

The Social Distribution Agent handles posting through 234 News' own authorised X, Facebook, Instagram and YouTube credentials. It accepts only an approved programme release and records a separate provider receipt for each destination. Monitoring credentials and posting credentials are separate concerns. Agent Reach does not publish.

No social channel is considered connected because Agent Reach can read it. Publishing readiness is checked independently by the newsroom's native social publisher.
