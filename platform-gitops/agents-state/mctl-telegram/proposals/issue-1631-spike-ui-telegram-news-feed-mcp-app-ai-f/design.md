# Design: issue-1631-spike-ui-telegram-news-feed-mcp-app-ai-f

This is a research spike. The only artifact it produces is a document
(`docs/spikes/news-feed-ai-free-ui.md`) plus a decision table. No server code,
dependency, configuration or deployment changes.

## Current state

Grounded in the clone at HEAD `2761b00` (Merge PR #1626).

MCP Apps surface:

- `internal/mcpui/app.go` hand-writes the SEP-1865 extension
  (`ExtensionID = "io.modelcontextprotocol/ui"`, `MIMEType =
  "text/html;profile=mcp-app"`) because the pinned mark3labs/mcp-go has no Apps
  helpers. `uiResourceMeta()` declares empty `connectDomains`,
  `resourceDomains`, `frameDomains`, `baseUriDomains`: Apps make no network
  call of their own.
- `ToolMetaFor` emits `_meta.ui.visibility = ["model","app"]`; its comment
  states visibility "is a host-side hint, not server authorization ... no code
  in this repository reads it".
- `internal/mcp/apps.go` `setWorkspaceToolVisibility` makes `telegram_dashboard`,
  `list_dialogs`, `get_messages`, `search_messages`,
  `get_connect_audience_report` app-accessible (`openai/widgetAccessible`) and
  still model-visible. Its comment: "The host must enforce it before proxying
  tools/call ... no trusted iframe origin signal."
- `internal/mcpui/workspace.html` (`ui://mctl-telegram/workspace-3.html`)
  transports via `window.parent.postMessage({jsonrpc:"2.0", ...}, "*")` and
  `request("tools/call", ...)` (lines ~105, ~126). Consequence: all Telegram
  content the App displays passes through the AI host, and the host can place
  any tool result into model context. The current design is therefore not an
  AI-free surface, and no `_meta`/visibility setting in this repo changes that.

Sponsored messages:

- `internal/mcp/sponsored.go`: `sponsoredToolGuidance` instructs the model to
  show sponsored items verbatim; `reportSponsoredViews` sends
  `messages.viewSponsoredMessage` "only when res is a successful result: the
  items were then returned to the caller", deduplicated by
  `telegram.SponsoredViews` (`internal/telegram/sponsored_views.go`,
  `SponsoredViewTTL = 5m`, issue #906). The Local Bridge daemon mirrors this
  (`cmd/local/daemon.go`, `sponsoredViews`). This is retrieval-as-view, which
  #1631 forbids for the feed. No click reporting exists.

Mini App / web:

- The only Mini App is the PA linking page (`internal/pa/linking`):
  `initdata.go` validates Telegram `initData` (errors `ErrInitDataMissing`,
  `ErrInitDataSignature`, `ErrInitDataExpired`), and `http.go` `pageHeaders`
  sets `no-store`, `no-referrer`, a nonce CSP restricted to self, and
  `frame-ancestors` that admit Telegram Web only for the Mini App page. This is
  reusable precedent for a user/account-bound, short-lived web surface.
- `internal/web` serves first-party pages; `internal/oauth` issues local-jwt
  tokens with scope ceilings.

Local Bridge:

- `internal/bridge/protocol.go` envelopes are `call`, `response`, `error`,
  `ping`, `pong`; there is no capability/hello negotiation. `DESIGN.md` states
  "the relay still sees every payload it routes". The #1621 capability
  negotiation is not present at this HEAD.

Isolation precedent:

- `openspec/changes/telegram-app-read-only-isolation/` (issue #1483 for #650)
  specifies a reviewed read-only Apps profile with its own issuer, datastore
  and synthetic identity, and "transport logs as identifiers and outcomes
  only". Config already gates it: `internal/config/config.go` refuses
  `telegram-workspace-read-only` unless `MCP_APPS_ENABLED=true`,
  `ALLOW_SEND=false`, `AUTH_REQUIRED=true`, `AUTH_MODE=local-jwt`.
- `BROADCAST_CONTENT_ENABLED` (config.go ~445) lets the operator refuse
  broadcast-channel content entirely; the feed is broadcast-channel content.
- Redaction: `internal/audit/redact.go` slog handler; tool spans in
  `internal/mcp/audit_span.go` (OpenTelemetry).

Dependencies: `go.mod` pins `github.com/gotd/td v0.163.0`. Its TL layer and
whether it contains feed RPCs could not be read (module source absent).

Deployed state checked:

- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram/values.yaml`: image tag
  `0.160.0`; `AUTH_MODE: local-jwt`, `AUTH_REQUIRED: "true"`,
  `ALLOW_SEND: "true"`, `MCP_APPS_ENABLED: "true"` (comment references #650),
  `MCP_APPS_WORKSPACE_ONLY: "true"`; `OAUTH_ALLOWED_IMPLICIT_HOSTS` lists
  claude.ai, claude.com, chatgpt.com, grok.com, app.notion.com, ray.run,
  antigravity.google, Google OAuth redirect hosts, cursor.com, town.com,
  loopback. So the workspace App (host-proxied) is live in production today.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram-preview/` exists (not read in
  detail).
- mctl MCP tools were not called; the gitops values were sufficient for the
  claims above. `BROADCAST_CONTENT_ENABLED` was not found by the grep used and
  its deployed value is therefore unknown (not "unset").
- Not observable from here: issues #1621/#1630/#1589/#650/#852/#851/#906 and PR
  #1628 bodies; gotd/td v0.163.0 source; any host's runtime behaviour.

## Proposed solution

A document-only spike with six sections matching the issue's research tasks.
The design below fixes the analysis method and the candidate architecture the
spike must evaluate, so the reviewer can check the document against it.

### 1. Surface comparison (synthetic fixtures only)

Trace each surface along: discovery, tool call and result, `ui://` resource and
host bridge, direct authenticated UI data retrieval, browser/frame/host
telemetry and logs, UI actions, fallback.

| Surface | Who sees feed bytes | Initial assessment |
|---|---|---|
| A. Standalone web client on the service origin (pattern of `internal/pa/linking` pages) | browser + mctl-telegram | Only candidate that can be AI-free by construction |
| B. Telegram Mini App | Telegram client + browser + mctl-telegram | Possible; blocked on Mini App terms and initData-to-account binding |
| C1. MCP App, data via host-proxied `tools/call` (current workspace pattern) | AI host (and potentially the model) | Not isolated; NO-GO for AI-free UI |
| C2. MCP App, data fetched directly by the iframe from the service with non-empty `connectDomains` | AI host controls the iframe, CSP and DOM | Unverified per host; host can still read DOM/screenshots/logs |

### 2. Minimal "open feed" tool (specified, not built)

`open_news_feed` (name provisional): no arguments that carry content; result
`{ "status": "opened" | "unavailable", "reason_code": <enum> }` plus
`_meta.ui.resourceUri`. It returns no Telegram text, summary, excerpt,
identifier, URL or per-peer count in `content`, `structuredContent` or `_meta`.
For surface C2 it may additionally return a one-time, short-lived (<=60s),
single-use launch code that the iframe exchanges directly with the service;
the spike must analyse that this code is itself model-visible and therefore
must be useless without the user's interactive session (bound to OAuth
subject, Telegram account, tenant and audience). For surface A the tool
returns only a link to the first-party page; no code. If any precondition
fails, the tool returns `unavailable` -- never content.

### 3. Authorization and user-action model

- Short-lived (minutes), audience-restricted tokens minted by `internal/oauth`
  for a dedicated feed audience; bound to user id, Telegram account id and
  tenant; no refresh token in the browser or host; `no-store` responses.
- Cross-tenant isolation through the existing pool keyed by user id; every
  request re-checks the binding.
- Every state change (like/dislike, mark read, subscribe/unsubscribe, sponsored
  click) is a separate POST from an explicit user gesture, CSRF-protected, with
  confirmation for subscription changes. No prefetch beyond the visible page;
  no background polling.
- Protected content (noforwards) is rendered without copy/download affordances
  and never cached server-side.
- Quotas per user per hour; retention: zero server-side persistence of feed
  content; logs carry identifiers and outcomes only (openspec precedent).
- If Telegram read-state semantics for the feed are unknown, the client shows
  nothing rather than risk silently changing or bypassing read state.

### 4. Sponsored messages

The spike must establish from pinned Telegram sources whether feed views carry
sponsored-message obligations distinct from channel history. Target design:
visible "Sponsored"/"Recommended" label, placement as documented, a view
reported only when an IntersectionObserver-style visibility event fires in a
genuinely displayed client, a click only on a real click, dedup per
(user, random_id) reusing `telegram.SponsoredViews` semantics but triggered by
the client event, not by retrieval. Unknown feed-ad semantics => pilot NO-GO.
Finding for #851/#906: current `reportSponsoredViews` conflates retrieval with
view; recorded, not changed here.

### 5. Protocol and bridge

Assess, without bumping or hand-encoding: the layer gotd/td v0.163.0 targets,
whether the feed RPCs exist there, and whether Layer 235 is required. For the
Local Bridge, document that a capability envelope is needed (not present today)
and that the relay sees all routed payloads, so Bridge mode does not change the
host-isolation answer. If Layer 235 is required and unavailable, the feed is
blocked regardless of UI choice.

### 6. Sequence diagrams, threat model, test plan, decision package

- Mermaid sequence diagrams for A, B, C1, C2 (discovery to render to action).
- Threat model (STRIDE-style): model-context leakage via tool result; host DOM
  or screenshot capture; host telemetry/retention; launch-code replay; token
  theft from iframe; cross-tenant mix-up; implicit feedback; retrieval counted
  as ad view; log/span leakage; prompt injection from feed content into model
  (moot if content never reaches model).
- Synthetic sentinel test plan: a fixed sentinel string
  (`SENTINEL-FEED-1631-<random>`) in synthetic feed fixtures; assert absence in
  `CallToolResult` content/structuredContent/_meta, audit rows, slog output via
  the redact handler, and OTel span attributes from `audit_span.go`. Each test
  is tagged LOCAL (provable in repo) or HOST (claim about a host; evidence must
  be pinned vendor docs or a separately approved host test).
- Decision package with three gates:
  - GO_UI: AI-free UI. Expected recommendation: DEFER for surface A pending
    #1630 and feed API availability; NO-GO for C1; C2 and B "unverified".
  - GO_PROBE: a live read-only probe; requires separately approved account,
    RPC allow-list, side-effect evidence and cap per #1621. Default: not granted.
  - GO_AI: AI digest/monitoring. HOLD pending #1630 and documented permission.
- Estimates for each surface if later approved.

## Alternatives

1. Reuse the workspace App pattern (C1) and mark feed tools app-only. Dropped:
   visibility is an unenforced host hint (`ToolMetaFor` comment), the host
   proxies and sees every byte, and the issue forbids treating visibility or
   iframe isolation as proof.
2. Return feed content to the model with instructions not to process it.
   Dropped: that is exactly the content-returning fallback the issue forbids;
   it also inherits `sponsoredToolGuidance`'s retrieval-as-view problem.
3. Build a prototype now to measure host behaviour empirically. Dropped: the
   issue forbids implementation and live RPCs; host behaviour observed once is
   not a guarantee anyway.
4. Introduce a new renderer (e.g. Loom). Dropped by issue scope.

## Platform impact

- Migrations: none. Backward compatibility: no runtime change; one new Markdown
  file under `docs/spikes/`. Check whether `docs/doc.go` or any docs test
  (`docs/*_test.go`) enumerates `docs/spikes/` files; if so, update it.
- Resource impact: none.
- Risks and mitigations:
  - Spike read as approval: the document header states it grants none of
    GO_UI/GO_PROBE/GO_AI and is not legal clearance.
  - Stale external evidence: every source pinned with date and SHA/hash.
  - Real identifiers leaking into fixtures: CLAUDE.md persona rule (Alice, Bob,
    Carol, Dana); `git grep` any numeric id before use.
  - Over-claiming host guarantees: LOCAL vs HOST tagging is mandatory.
