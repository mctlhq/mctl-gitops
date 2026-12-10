# Tasks: issue-1631-spike-ui-telegram-news-feed-mcp-app-ai-f

All tasks are research and documentation. No code, dependency, config, GitOps
or deployment change; no live account, RPC or ad event.

- [ ] 1. Pin sources: record repo HEAD SHA; fetch and pin (URL, retrieval date, SHA or content hash) the MCP Apps / SEP-1865 spec, each in-scope host's MCP Apps and data-retention docs, Telegram API terms (incl. sponsored messages), Telegram Mini App terms, the TL schema for the layer containing the feed RPCs, gotd/td v0.163.0 `tg` package source, and the bodies of #1621, PR #1628, #1630, #1589, #650, #852, #851, #906. — DoD: a "Sources" table in `docs/spikes/news-feed-ai-free-ui.md`; anything unobtainable is listed as an explicit unknown.
- [ ] 2. Surface comparison (depends on 1) — trace standalone web client, Mini App, MCP App C1 (host-proxied `tools/call`, as in `internal/mcpui/workspace.html`) and C2 (direct iframe fetch) across discovery, tool call/result, `ui://` resource and host bridge, direct retrieval, telemetry/logs, UI actions, fallback. — DoD: comparison table plus one Mermaid sequence diagram per surface, synthetic fixtures only.
- [ ] 3. Host matrix (depends on 1, 2) — for each host in `OAUTH_ALLOWED_IMPLICIT_HOSTS` that claims MCP Apps support: CSP/connect-src handling, whether the iframe may reach a non-host origin, auth capabilities, DOM/screenshot access, telemetry and retention. — DoD: each host classified supported / unverified / unsupported with a pinned source per cell; no "supported" without evidence.
- [ ] 4. Open-feed tool specification (depends on 2, 3) — specify `open_news_feed` result schema (status + reason_code + `_meta.ui.resourceUri`, optional single-use launch code for C2), the fail-closed paths, and why `visibility`, `openai/widgetAccessible`, structuredContent and `_meta` are not isolation. — DoD: schema and an enumerated list of fields proven content-free.
- [ ] 5. Authorization and user-action model (depends on 4) — short-lived user/account/tenant-bound tokens via `internal/oauth`, no long-lived browser/host secrets, cross-tenant isolation, explicit gestures for every state change, protected content handling, quotas, zero content retention, read-state semantics. Reuse `internal/pa/linking` `pageHeaders` / `initdata.go` as precedent. — DoD: section with proposed defaults and the items requiring #1630 decision.
- [ ] 6. Sponsored-message analysis (depends on 1) — establish documented feed ad obligations/events; design labeling, placement, view on genuine display, click on genuine click, dedup; record the finding that `reportSponsoredViews` (`internal/mcp/sponsored.go`) and `cmd/local/daemon.go` report views on retrieval. — DoD: section ending in an explicit "known / unknown => pilot NO-GO" verdict; cross-links #851/#906/#1630.
- [ ] 7. Protocol and bridge assessment (depends on 1) — layer of gotd/td v0.163.0 vs Layer 235; feed RPC availability; Local Bridge capability negotiation (absent from `internal/bridge/protocol.go` today) and relay visibility. — DoD: section with blocked/unblocked verdict; no bump or hand-encoded RPC proposed as part of this spike.
- [ ] 8. Threat model and synthetic test plan (depends on 2-7) — STRIDE threat table; sentinel tests tagged LOCAL or HOST. — DoD: every threat maps to a mitigation or to "blocks feature"; every test has a tag and a target file/package.
- [ ] 9. Decision package and estimates (depends on 8) — GO/DEFER/NO-GO for AI-free UI and separately for AI processing; GO_UI / GO_PROBE / GO_AI gate definitions and prerequisites; estimates per surface. — DoD: decision table; document header states it grants no gate, no DevLoop execution and no legal clearance.
- [ ] 10. Independent review (depends on 9) — open a docs-only PR; request review from someone other than the author at the exact head SHA; resolve findings in-thread. — DoD: approving review recorded against the pinned SHA; merged with `gh pr merge --merge`.

## Tests

The spike ships no code, so tests are document checks; the sentinel tests are
specified for a later implementation, not run here.

- [ ] T1. Existing CI passes on the docs-only PR (`go test ./docs/...` covers docs tests such as `docs/runbook_test.go`, `docs/troubleshooting_test.go`).
- [ ] T2. Fixture audit: every identifier in the document is synthetic (Alice/Bob/Carol/Dana personas; `git grep` on any numeric id).
- [ ] T3. Source audit: every external claim has URL + date + SHA/hash, or is listed under unknowns.
- [ ] T4. Consistency audit: no host is "supported" without a pinned source; C1 is not recommended for GO_UI; no content-returning fallback appears anywhere.
- [ ] T5. Specified (future, LOCAL): sentinel string absent from `CallToolResult` content/structuredContent/_meta of `open_news_feed`, audit rows, slog output through `internal/audit/redact.go`, and span attributes from `internal/mcp/audit_span.go`.
- [ ] T6. Specified (future, LOCAL): no `messages.viewSponsoredMessage` is sent on feed retrieval; only on a client view event; dedup per (user, random_id).
- [ ] T7. Specified (future, HOST): per-host evidence that model context did not receive the sentinel; explicitly not a local guarantee.

## Rollback

Docs-only: revert the merge commit that added `docs/spikes/news-feed-ai-free-ui.md`.
Nothing is deployed, configured or persisted, so no runtime rollback exists or
is needed.
