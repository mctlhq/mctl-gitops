# Spike: Telegram News Feed MCP App -- AI-free content rendering and host isolation (research only)

## Context

Issue #1631 asks for a research-only spike: can a user-directed client surface
of mctl-telegram show Telegram's "News Added" / "For You" feed to the user
without any Telegram-derived content reaching an AI model, an AI host, or this
service's logs and telemetry? The issue frames this as a hypothesis, not as
clearance from Telegram, and explicitly forbids implementation, live accounts,
live RPCs, ad events, deployment and external correspondence. The output is a
decision package with separate GO_UI / GO_PROBE / GO_AI gates.

This matters because the server's existing MCP Apps surface is NOT AI-free by
construction. The workspace App (`internal/mcpui/workspace.html`) obtains its
data by sending `tools/call` over `window.parent.postMessage` to the AI host,
which proxies the call to `/mcp`; every byte of Telegram content therefore
transits the host, and the backing tools (`list_dialogs`, `get_messages`,
`search_messages`, see `setWorkspaceToolVisibility` in `internal/mcp/apps.go`)
are `visibility: ["model","app"]`. Separately, `reportSponsoredViews` in
`internal/mcp/sponsored.go` reports `messages.viewSponsoredMessage` when a tool
result is returned -- i.e. it treats retrieval as a view, which the issue says a
feed design must never do. The spike has to say, with evidence, whether any
surface can avoid both properties, and fail closed where it cannot.

## User stories

- AS a Telegram user of mctl-telegram I WANT to read my News feed in a client
  surface I chose SO THAT I can see it without my channel content being sent to
  an AI model.
- AS the service operator I WANT a decision package with separate GO_UI,
  GO_PROBE and GO_AI gates SO THAT approving a read-only UI never implicitly
  approves a live probe or AI processing.
- AS a security reviewer I WANT a threat model, host matrix and synthetic
  sentinel test plan pinned to an exact commit SHA SO THAT I can verify claims
  independently instead of trusting the author.
- AS the policy owner (#1630) I WANT every Telegram-terms and sponsored-message
  assumption backed by dated, pinned evidence or listed as an explicit unknown
  SO THAT unknown semantics block the feature rather than being guessed.

## Acceptance criteria (EARS)

Spike deliverables:

- WHEN the spike completes THE SYSTEM SHALL produce a single research document
  under `docs/spikes/` containing: a surface comparison (standalone web client,
  Telegram Mini App, MCP App), a host matrix with each host classified as
  supported / unverified / unsupported, a threat model, sequence diagrams, a
  synthetic test plan, estimates, explicit unknowns, and a decision table with
  separate GO/DEFER/NO-GO verdicts for AI-free UI and for AI processing.
- WHEN the document cites an external source (MCP Apps / SEP-1865 text, host
  documentation, Telegram API terms, Telegram Mini App terms, gotd/td source,
  TL schema) THE SYSTEM SHALL record its URL, the retrieval date, and a commit
  SHA or content hash.
- WHEN the document is submitted for review THE SYSTEM SHALL name the exact
  repository commit SHA it was written against, and the review SHALL be by a
  reviewer other than the author.
- WHEN a host's isolation, CSP/connect-src, network/auth capability or data
  retention cannot be established from pinned evidence THE SYSTEM SHALL
  classify that host as "unverified" or "unsupported", never "supported".

Isolation design (to be specified, not built):

- THE SYSTEM SHALL specify an "open feed" tool whose model-visible result
  (content, structuredContent and _meta alike) contains no Telegram message
  text, derived summary, excerpt, channel or message identifier, URL, media,
  count tied to a specific peer, or other sensitive metadata.
- THE SYSTEM SHALL NOT treat structuredContent, _meta, tool `visibility`
  flags, `openai/widgetAccessible`, or iframe sandboxing as proof that a host
  never receives feed data; the document SHALL state which party enforces each
  of these and that `internal/mcpui` itself never reads `visibility`.
- IF feed content would reach the App only through host-proxied `tools/call`
  THEN THE SYSTEM SHALL classify that path as non-isolated and SHALL NOT
  recommend it for GO_UI.
- IF isolation cannot be established for a surface THEN THE SYSTEM SHALL
  specify fail-closed behaviour (no feed rendered) or redirect to the
  standalone web client, and SHALL NOT specify any fallback that returns feed
  content through a model-visible tool result.
- WHILE a feed view is open THE SYSTEM SHALL require short-lived credentials
  bound to one user and one Telegram account, SHALL keep no long-lived secret in
  the browser or host, and SHALL enforce cross-tenant isolation, quotas and a
  stated retention period.
- THE SYSTEM SHALL specify that likes/dislikes, read-state changes,
  subscription changes and any feedback signal happen only on an explicit user
  gesture, never automatically or implicitly, and no hidden prefetch/scraping.
- IF the feed's Telegram read-state, protected-content (noforwards) or
  advertising semantics are not documented and supported THEN THE SYSTEM SHALL
  record the feature as blocked.

Sponsored messages:

- THE SYSTEM SHALL specify that a sponsored-message view is reported only on a
  genuine user-visible display event and a click only on a genuine user click,
  deduplicated per user and item, and that API or tool retrieval is never a
  view.
- IF feed-specific sponsored-message obligations or events are not documented
  THEN THE SYSTEM SHALL mark the pilot NO-GO for that reason.
- THE SYSTEM SHALL record that current `reportSponsoredViews`
  (`internal/mcp/sponsored.go`) reports views on retrieval and that this
  behaviour SHALL NOT be reused for the feed.

Protocol / dependency:

- THE SYSTEM SHALL assess whether the feed requires client Layer 235, which
  layer the pinned `github.com/gotd/td v0.163.0` speaks, and whether the Local
  Bridge (`internal/bridge/protocol.go`) can negotiate the capability, without
  bumping dependencies or hand-encoding any RPC.

Tests (plan only):

- THE SYSTEM SHALL specify sentinel tests proving a synthetic sentinel string
  never appears in model-bound tool results, structuredContent, _meta, audit
  rows, slog output or OpenTelemetry spans, and SHALL label each test as a
  local (in-repo) guarantee or a host-side (unverifiable locally) claim.

Governance:

- WHILE GO_AI is not granted THE SYSTEM SHALL keep AI digest and monitoring of
  the feed on HOLD pending #1630 and documented permission.
- WHILE GO_PROBE is not granted THE SYSTEM SHALL perform no live Telegram RPC,
  use no real account, and emit no ad event.

## Out of scope

- Any code change to the Go server, `internal/mcpui`, the Local Bridge, or
  dependencies (including a gotd/td bump or hand-encoded TL).
- Any live account, live RPC, ad view/click event, deployment, GitOps change,
  user-data export, or contact with Telegram, host vendors or third parties.
- Legal clearance; the spike produces evidence and unknowns, not permission.
- Introducing Loom or any new renderer; only the existing MCP Apps / web /
  Mini App architecture is assessed.
- Authorising a DevLoop implementation run; filing or approving this spike
  grants none of GO_UI, GO_PROBE or GO_AI.
- Changing the existing sponsored-view behaviour of `get_messages` /
  `get_unread_messages` (recorded as a finding for #851/#906, not fixed here).

## Open questions

- Issues #1621, #1630 and PR #1628 are not in this clone (HEAD `2761b00`). The
  "capability negotiation" from #1621 does not exist in
  `internal/bridge/protocol.go`, whose envelope types are only
  call/response/error/ping/pong. Assumed: it is a proposal in PR #1628; the
  spike must pin that PR's SHA before relying on it.
- The exact feed RPC names and whether they exist at Layer 235 were not
  verifiable here: the gotd/td module source is not present in this sandbox.
  The spike must pin the TL schema and gotd/td `tg` package source at a SHA.
- Which AI hosts are in scope for the host matrix. Assumed: the hosts already
  admitted by `OAUTH_ALLOWED_IMPLICIT_HOSTS` in the deployed values (Claude,
  ChatGPT, Grok, Notion, Cursor, Town, Google, ray.run, Antigravity), with only
  those claiming MCP Apps support assessed in depth.
- Whether a Telegram Mini App may display a user's own feed fetched through a
  server-side MTProto session (identity/account binding to the Mini App's
  `initData` user). Treated as an unknown that blocks that surface until
  pinned terms say otherwise.
- Retention period and quota values are policy decisions for #1630; the spike
  proposes defaults but does not decide them.
