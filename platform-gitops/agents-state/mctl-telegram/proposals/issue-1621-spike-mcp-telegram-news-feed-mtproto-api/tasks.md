# Tasks: issue-1621-spike-mcp-telegram-news-feed-mtproto-api

- [ ] 1. Pin schema sources: find the commits of the official client schemas (tdesktop `api.tl`, Telegram-iOS/macOS, Android `TLRPC`) that first carry `feed.*` and `for_news`, record the core.telegram.org/schema state on the read date, and find the first gotd/td release (if any) whose generated `tg` has them. — DoD: the report's "Source pinning" table has a commit URL or an explicit `UNKNOWN` for each source, with the read date.
- [ ] 2. Build the RPC availability matrix for all ten candidate methods (depends on 1). — DoD: each row has constructor ID, signature, layer, read/write class and status (`documented`/`observed`/`UNVERIFIED`/`UNKNOWN`). No row relies only on the telegra.ph preview without being marked `UNVERIFIED`.
- [ ] 3. Compatibility analysis of upgrading from gotd/td v0.163.0 (depends on 1). — DoD: the report lists the generated-surface diff for `ChannelsJoinChannelRequest`, `MessagesGetSponsoredMessagesRequest`/`SponsoredMessage`, and new update/dialog constructors. It says what `internal/telegram/sponsored.go`, `callerror.go`, `dialogs_snapshot.go` and `updatestate.go` would need, and gives the Local Bridge daemon version-skew rule.
- [ ] 4. Read-only probe on a dedicated, consenting test account (depends on 2, 3). Use only `feed.getFeed`, `feed.getForYou`, `feed.getInterestCategories`, with a bounded call count, through a throwaway harness that is not merged. — DoD: per account class (Premium/non-Premium, hosted vs Local Bridge) the matrix records the actual RPC errors, pagination/hash, grouping, source metadata and unread semantics. If there is no account or no capable build, the blocker is recorded with its owner. No mutating method was called and no message body was stored.
- [ ] 5. Dialogs/updates interaction (depends on 4 or recorded as blocked). — DoD: the report states whether news-only subscriptions appear in dialogs, unread counts, search and history, describes Added vs For You and source discovery, and separates fetch from feedback.
- [ ] 6. Terms and compliance review. — DoD: the report cites the three policy URLs and maps reading / summarisation / aggregation / monitoring to permitted / conditional / not permitted. It covers consent, sponsored handling consistent with `BROADCAST_CONTENT_ENABLED` and `internal/telegram/sponsored.go`, protected content, retention and export, and states "no live content to models before clearance".
- [ ] 7. Draft MCP contracts (depends on 3, 6). — DoD: the report gives draft tool names, input/output schemas, scopes (`telegram:feed:read`, `telegram:feed:manage`), default-off flags, confirm-pattern writes, `WrapUntrustedContent` wrapping, the error classes (disabled / unsupported layer / not entitled / rate limited / empty), quotas, per-account isolation and a test plan. Examples use synthetic personas only. No change to `internal/mcp` or `docs/tool-descriptors.json`.
- [ ] 8. Backlog verdicts and phasing (depends on 2-7). — DoD: GO/DEFER/NO-GO for each backlog item, with dependencies, rough estimates and the gates that would change each verdict. Automatic engagement is NO-GO.
- [ ] 9. Commit `docs/reports/telegram-news-feed-spike.md` in a `docs:` PR linking #1621, #1220, #1173 and #1115. — DoD: the PR changes only that file (plus an index link if `docs/reports` has one), and `go test ./docs/...` passes.

## Tests

- [ ] T1. `go test ./...` passes unchanged. The spike adds no Go code, and `docs/tool-descriptors.json` is byte-identical.
- [ ] T2. Review check: every capability row in the report carries a status marker and a source link or `UNKNOWN`.
- [ ] T3. Review check: `git grep` over the report shows no real account id, handle, phone number or message body. Only `Alice`/`Bob`/`Carol`/`Dana` synthetic fixtures appear.
- [ ] T4. Review check: the probe log in the report lists only read methods and a call count within the stated bound.

## Rollback

Revert the docs PR. No code, flag, gitops value or data changes, so nothing else needs rolling back. If a probe was run, delete the test account's local session file and revoke its authorization in Telegram's active sessions list.
