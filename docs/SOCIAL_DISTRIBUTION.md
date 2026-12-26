# 234 News social distribution

## Supported publishing channels

The active release destinations are the 234 News website, YouTube, Facebook Pages, Instagram Professional accounts and TikTok. **X is intentionally excluded**: the project will not incur X API charges.

The release publisher queues only destinations for which server-side credentials and required capability checks are present. No channel is marked published until its provider returns a publication identifier. Website and YouTube remain separate first-party/native publisher paths; Facebook, Instagram and TikTok use the social distribution worker.

## Approval and delivery

1. A named editor approves a broadcast release and its underlying programme master.
2. The distribution worker validates the destination credentials and media URL.
3. Platform-specific metadata is rendered from the approved canonical release.
4. A provider job publishes the correct rendition and records its external ID, public URL, attempts and error receipt in `broadcast_publications`.
5. Transient failures can be retried. A successful result on one platform does not mark another platform successful.

The Social Distribution Agent is gated by named release approval, platform account authorisation, channel-specific content review and synthetic-media disclosure. It does not publish unapproved stories or send personal DMs.

## Facebook Page

- The current adapter uses Meta Graph API Page Videos: `POST /{page-id}/videos`.
- Creating and publishing a Page video requires a Page access token requested by a person with the Page `CREATE_CONTENT` task, plus `pages_manage_posts`, `pages_read_engagement` and `pages_show_list` permissions.
- Server-side variables: `FACEBOOK_PAGE_ID`, `FACEBOOK_PAGE_ACCESS_TOKEN`, optional `FACEBOOK_PAGE_LABEL`.
- The approved master must be publicly fetchable over HTTPS. The adapter does not publish to personal timelines or groups.
- The owner/admin must authorize the official Meta app and complete any review/verification that Meta requires for the requested access. A token supplied to the server is not evidence of a successful public post.

## Instagram Reels

- The current adapter uses Instagram Login at `graph.instagram.com` and the professional-account Reels container flow: create container, poll processing status, then call `media_publish`.
- The account must be a Professional Business or Creator account. Consumer personal accounts are not supported by this publishing path.
- Instagram Login requires the applicable `instagram_business_basic` and `instagram_business_content_publish` permissions. An alternative Facebook Login integration uses different permissions and requires the Instagram account to be connected to a Facebook Page; do not mix the two login paths.
- Server-side variables: `INSTAGRAM_USER_ID`, `INSTAGRAM_ACCESS_TOKEN`, `INSTAGRAM_ACCOUNT_LABEL`, `META_GRAPH_API_VERSION`.
- Media must be available through a publicly fetchable HTTPS URL while Meta processes the container.

## TikTok Direct Post

- The current adapter uses TikTok Content Posting API Direct Post: query creator information, check the owner-selected privacy option, initialise a video post using `PULL_FROM_URL`, then poll the publish status.
- Required variables: `TIKTOK_ACCESS_TOKEN`, `TIKTOK_PRIVACY_LEVEL`, and `TIKTOK_CONTENT_POSTING_AUDITED=true`. Keep the client key, client secret and rotating refresh token in the private secret store when the OAuth callback/token persistence work is deployed.
- The adapter refuses publication if the app audit has not passed, the creator's current privacy options do not include the configured choice, the token is missing or the URL is not HTTPS.
- Comments, duet and stitch default to disabled. Enable them only after explicit account-owner approval.
- The account owner must authorize the app for `video.publish`, choose the allowed privacy level in the connected account flow, and complete TikTok's Content Posting API audit. Before audit approval, TikTok restricts Direct Posts to private visibility.
- The source video should be a platform-ready vertical rendition. The current master-publishing path does not yet prove that a 9:16 TikTok cut exists for every programme; do not treat a landscape programme master as a finished short-form deliverable.

## YouTube

The native YouTube publisher uses Google OAuth 2.0 and YouTube Data API resumable uploads; the live path creates a broadcast and stream, binds them, and requires a separate authorised start transition. Required server-side OAuth settings are `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`, and optional `YOUTUBE_CHANNEL_ID`. Upload and live-broadcast actions remain blocked until the correct 234 News owner account is authorised and verified. Quota must be checked in the Google Cloud project before enabling volume publishing.

## Secrets and account authorization

All access and refresh tokens must stay in a private environment or server-side secret manager. Never put tokens in browser JavaScript, public API responses, Git commits, GitHub issues or logs. The account owner must complete the official provider consent screen; ChatGPT cannot accept the user's password or silently authorize accounts.

Before production activation:
- create/verify the official provider developer apps and redirect URLs;
- authorize the 234 News accounts and the minimum required scopes;
- persist rotating tokens securely and test refresh before relying on scheduled jobs;
- verify account identity and Page/Professional account permissions;
- use private/draft/test-account publication where the provider supports it;
- inspect the first real external publication receipt manually.

## Editorial and audience safeguards

- Never fabricate breaking claims, quotes, statistics, guest endorsements or official statements.
- Adapt each channel's format from the canonical approved story; do not copy competitors' text, branding, graphics or footage.
- Preserve material corrections and source links.
- Disclose synthetic presenter media where required.
- TikTok, Instagram and Facebook each need suitable platform-specific formats; do not blindly post one landscape master everywhere.
- Guest invitations remain in the separate approval-gated Relations workflow. The release publisher does not send DMs or unsolicited personal messages.
