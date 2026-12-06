# Spike: Telegram News / For You feed over MTProto and MCP

## Context

Issue #1621 asks whether the new Telegram News / For You feed can be offered through
tg.mctl.ai using authorized MTProto clients only. That means no spoofed eligibility,
no scraping fallback, and no bypass of the governance this service already has
(scopes, send gate, broadcast-content kill switch, sponsored-message obligations).
The only evidence so far is a Layer 235 preview (Android 13.3.2 build 7356, 2026-11-24)
that lists candidate RPCs (`feed.getFeed`, `feed.getForYou`, `feed.getInterestCategories`,
`feed.setInterestCategories`, `feed.readFeed`, `channels.editChannelNews`, `feed.likePost`,
`feed.dislikePost`, `messages.reportFeedEvents`, and a `for_news` flag on
`channels.joinChannel`). The public schema at core.telegram.org/schema does not yet show
them. The service pins `github.com/gotd/td v0.163.0` (`go.mod`), whose generated `tg`
package is the only MTProto surface hosted sessions and the Local Bridge daemon have.

This is a research-only spike. Its output is one evidence-backed report in the
repository (`docs/reports/telegram-news-feed-spike.md`) containing: a pinned RPC
availability matrix, a gotd/td and Local Bridge compatibility analysis, a terms and
compliance review, draft MCP contracts (scopes, flags, errors), and a GO / DEFER / NO-GO
verdict per backlog capability. It ships no tool, flag, migration or deploy. Feed content
is also a channel-post surface that would reach an AI model, which raises the same
API-terms §3.3 and sponsored-message questions that `BROADCAST_CONTENT_ENABLED` and
`internal/telegram/sponsored.go` already answer for channel reads. The spike must
reconcile with that precedent and not create a second, weaker path.

## User stories

- AS a product owner I WANT an evidence-backed GO/DEFER/NO-GO per feed capability SO THAT I approve or decline delivery work knowing the API, terms and cost risks.
- AS a maintainer I WANT a compatibility analysis of upgrading gotd/td to a feed-capable layer SO THAT a later layer bump does not regress `channels.joinChannel`, sponsored messages or Local Bridge daemons.
- AS a security/compliance reviewer I WANT the terms, consent, ads, retention and untrusted-content implications written down before any code SO THAT no feed content reaches a model before policy clearance.
- AS an MCP client user I WANT a draft, read-only contract that distinguishes "unsupported / not entitled" from "empty" SO THAT a later implementation never shows a missing feature as an empty feed.

## Acceptance criteria (EARS)

- WHEN the spike report is delivered THE SYSTEM SHALL include an RPC matrix that gives, for each candidate method: the constructor ID and signature, a pinned source (commit URL of an official client's schema or a public schema revision), its layer, and its status (`documented`, `observed`, `UNVERIFIED` or `UNKNOWN`).
- WHEN a method's signature is taken only from the telegra.ph preview THE SYSTEM SHALL mark it `UNVERIFIED` and SHALL NOT treat it as a stable contract.
- WHEN the report assesses the MTProto dependency THE SYSTEM SHALL state whether `gotd/td v0.163.0` and any newer release generate the feed methods and `for_news`, which layer each one targets, and what a bump changes for `ChannelsJoinChannelRequest`, `MessagesGetSponsoredMessagesRequest` and the layer handling in `internal/telegram/sponsored.go` and `internal/telegram/callerror.go`.
- WHEN the report covers the Local Bridge THE SYSTEM SHALL state that daemons (`cmd/local`) carry their own gotd/td build, and SHALL describe how a hosted/daemon version skew would surface to the caller.
- THE SYSTEM SHALL split this work into two stages. Stage GO_RESEARCH (this approval) is static analysis only: source code, TL schemas, release notes and documentation. Stage GO_PROBE (real MTProto requests on a test account) is NOT authorized by approving this proposal; it needs a separate owner GO recorded on issue #1621 that names the test account and its owner, the exact method allow-list and a hard cap on RPC calls. Without that GO the probe is recorded as `NOT AUTHORIZED`, not skipped silently and not run.
- WHEN a GO_PROBE is given THE SYSTEM SHALL use only that dedicated, consenting test account, read-only methods from the allow-list (`feed.getFeed`, `feed.getForYou`, `feed.getInterestCategories`), no more than the GO's call cap (proposed default: 20 RPC calls per account class, sequential, stopping at the first `FLOOD_WAIT` or unexpected error, no retry loops), and no personal or production session, and SHALL record the actual RPC errors, pagination/offset/hash fields, grouping, source metadata and unread semantics.
- THE SYSTEM SHALL NOT start a probe until the terms and compliance review (task 6) has recorded that the experiment itself is permitted, and the side-effect classification below is complete for every method in the allow-list.
- WHEN the report classifies a feed RPC as read-only THE SYSTEM SHALL NOT rely on its name: it SHALL record evidence on whether the call changes read state, recommendation or ranking signals, view statistics or advertising events, and SHALL mark any of these `UNKNOWN` when no source states it. A method with an `UNKNOWN` side effect is not eligible for the probe.
- IF no GO_PROBE, no consenting test account or no feed-capable client build is available THEN THE SYSTEM SHALL record the probe as an explicit blocker with its owner, and SHALL NOT substitute scraping, eligibility spoofing or a production session.
- WHEN the report covers the user-facing digest and thematic-monitoring backlog items THE SYSTEM SHALL decide, per item, the delivery form (MCP tool, MCP resource, PA workflow or scheduled task) with reasons, state that none of them is built before policy clearance, and keep the low-level feed read and manage tools separate from these higher-level products.
- WHEN the final research report is ready THE SYSTEM SHALL record, in its header, the versions and read dates of every source, the access limitations hit, and the hypotheses that remain unverified; and SHALL have it independently reviewed (a reviewer other than the author) against an exact commit SHA of the PR head, recording that SHA in the PR. A review of an earlier head is not a review of the final one.
- WHILE the spike is open THE SYSTEM SHALL NOT call any mutating feed method (`feed.setInterestCategories`, `feed.readFeed`, `feed.likePost`, `feed.dislikePost`, `messages.reportFeedEvents`, `channels.editChannelNews`, `channels.joinChannel` with `for_news`).
- WHEN the report reviews terms THE SYSTEM SHALL cite core.telegram.org/api/terms, telegram.org/tos/content-licensing and core.telegram.org/api/sponsored-messages, and SHALL state, for each backlog capability, whether user-directed reading, AI summarisation, aggregation and monitoring are permitted, what consent is needed, and how sponsored items in the feed are labelled and reported, consistent with the existing `BROADCAST_CONTENT_ENABLED` and `Sponsored` handling.
- WHEN the report proposes MCP contracts THE SYSTEM SHALL keep reads and writes under separate scopes, put every surface behind a default-off flag, require every write to go through the existing confirmation/send-gate pattern, and wrap feed post text with `WrapUntrustedContent` (`internal/mcp/format.go`).
- WHEN the draft contract describes errors THE SYSTEM SHALL define distinct outcomes for feature disabled, layer unsupported, account not entitled, and genuinely empty feed, and SHALL never map an RPC error to an empty result.
- WHEN the report closes THE SYSTEM SHALL give a GO, DEFER or NO-GO for each backlog item (P1 Added feed, P1 For You and query, P1 digest, P2 sources and interests, P1 thematic monitoring, and the excluded automatic engagement), with dependencies and estimates.
- WHILE no policy clearance is recorded THE SYSTEM SHALL use only synthetic fixtures (personas `Alice`, `Bob`, `Carol`, `Dana`) for any AI, digest or monitoring design example.

## Out of scope

- Implementing, registering or snapshotting any MCP tool. `docs/tool-descriptors.json` and `internal/mcp/toolscopes.go` are not changed.
- Bumping `gotd/td` in `go.mod`, or any change to the Local Bridge protocol.
- Any deploy, gitops change, flag flip, production credential or persistent harvesting of feed content.
- Sending live feed content to any model.
- Any real MTProto request (stage GO_PROBE needs its own owner GO).
- Automatic likes, dislikes, read acknowledgements, feed-event reports or news subscriptions.

## Open questions

- Does an official client schema (tdesktop `Telegram/SourceFiles/mtproto/scheme/api.tl`, Telegram-iOS/macOS, or Android `TLRPC`) at a pinnable commit already contain the feed constructors? The preview is the only evidence the issue gives, and this run could not reach the network or the Go module cache to check.
- Which dedicated, consenting test account (Premium and non-Premium) may be used for the read-only probe, and who owns its session? Until this is named the probe stays a recorded blocker.
- Does the Local Bridge daemon gotd/td version always match the server's, or can old daemons stay connected after a bump? The answer decides whether an "unsupported layer" error is needed per account.
- Are news-only subscriptions governed by API terms §3.3 like broadcast channel posts? Does the feed response carry its own sponsored items, or does the client fetch them per channel with `messages.getSponsoredMessages`?
- How should cost and rate limits for thematic monitoring be budgeted against the shared FLOOD_WAIT handling (`internal/telegram/floodwait.go`)?
