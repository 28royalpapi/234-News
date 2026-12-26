# 234 News social distribution

## Publishing model

Social posting is a controlled newsroom distribution step, not an unrestricted agent action. The workflow is:

1. An editor approves a broadcast release and its underlying programme master.
2. The publisher checks configured 234 News accounts and generates platform-specific copy.
3. Only configured destinations are queued: X, Facebook Page and Instagram Professional account. The existing YouTube publisher remains separate.
4. Each destination records its own job status, external ID, public URL, attempts and error receipt in `broadcast_publications`.
5. A failure on one destination does not falsely mark another as published. Transient failures can be retried.

The Social Distribution Agent is gated by named release approval, platform account authorisation, platform-specific content review and synthetic-media disclosure. It does not publish unapproved stories or send personal DMs.

## Platform requirements

### X

- Endpoint: `POST https://api.x.com/2/tweets`.
- Authentication: user-context OAuth 2.0 bearer token with `tweet.write`; account setup should also grant `tweet.read`, `users.read` and `offline.access` for authorization-code/PKCE.
- Server-side variable: `X_USER_ACCESS_TOKEN`.
- This adapter currently consumes a user access token supplied by an operator. It does not yet run the user-consent/OAuth callback flow or refresh rotating credentials; token expiry requires an authorised credential refresh.
- X currently bills pay-per-use, not the older fixed Basic subscription. Its published pricing page lists Post Create at US$0.015 per request and Post Create with a URL at US$0.20 per request. Since newsroom links are included, budget the URL-inclusive price per post and check the Developer Console before enabling automated volume.

### Facebook Page

- Endpoint: `POST /{page-id}/feed` on the configured Meta Graph API version.
- Requires a Page access token and the Page `CREATE_CONTENT` task, with `pages_manage_posts`, `pages_read_engagement` and `pages_show_list` permissions.
- Server-side variables: `FACEBOOK_PAGE_ID`, `FACEBOOK_PAGE_ACCESS_TOKEN`.
- The adapter publishes the approved MP4 as a native Page video through `/{page-id}/videos` using Meta's `file_url` parameter. The source media URL must be publicly fetchable over HTTPS. It does not publish to personal timelines or groups.

### Instagram

- Uses the Instagram API with Instagram Login at `graph.instagram.com`; this supports a Professional Business or Creator account without requiring a Facebook Page connection.
- Requires `instagram_business_basic` and `instagram_business_content_publishing`, account authorisation and a publicly fetchable HTTPS MP4 URL.
- Creates a Reels media container, waits until processing status is `FINISHED`, then calls `media_publish`.
- Server-side variables: `INSTAGRAM_USER_ID`, `INSTAGRAM_ACCESS_TOKEN`, `META_GRAPH_API_VERSION`.
- Personal Instagram accounts are not supported by this publishing path.

### YouTube

The existing YouTube publisher remains the native uploader and uses OAuth 2.0. Upload and live-broadcast operations require an authorised 234 News channel and server-side OAuth credentials.

## Credentials and deployment

All access tokens must be stored in the persistent host's secret manager or private `.env` file. Never place them in browser JavaScript, a public API response, Git commits, issues or logs.

The implementation reports whether credentials are configured; it does not claim an account is authorised until a provider request is accepted. Before production activation:
- create the official developer applications;
- complete each provider's OAuth consent and app-review process as required;
- connect the intended 234 News accounts;
- verify account ownership, scopes and token lifecycle;
- test using private/draft or test-account content where the provider supports it;
- approve the first real release manually and inspect external publication receipts.

## Editorial and audience safety

- Never fabricate breaking-news claims, quotes, statistics, guest endorsements or official statements.
- Use the approved release title, description, sources and public master only.
- Platform copy may be shortened to fit limits, but must not change factual meaning or omit material corrections.
- Disclose synthetic presenter media.
- Do not impersonate NTA, Arise or another publisher. Social monitoring is for learning broad format, cadence and topic patterns, not copying wording, branding or original creative.
- Agent Reach is a read/search research tool, not the publisher. Native adapters in 234 News perform publishing after approval.
- Email and direct-message outreach remain in the separate approval-gated Guest Relations workflow; the release publisher does not send DMs or unsolicited personal messages.
