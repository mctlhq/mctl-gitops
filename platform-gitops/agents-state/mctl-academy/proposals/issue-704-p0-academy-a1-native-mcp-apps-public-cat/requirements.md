# Academy A1: native MCP App for the public catalog and course viewer

## Context

Issue mctlhq/mctl-academy#704 (parent epic #634, roadmap v1.2 / A1) asks for a
read-only, research-grade proposal for a native MCP App (the MCP Apps
extension, `io.modelcontextprotocol/ui`, view protocol `2026-01-26`) on the
anonymous public endpoint `/mcp`. The App renders the two existing tools,
`academy_catalog` and `academy_course`, as one interactive card. A learner can
open a course from the catalog, and go back, inside the same card with zero
mandatory model turns. The issue also asks for a local/synthetic conformance
PoC, a host matrix and an OAuth re-consent test plan as inputs to A2, a
numeric size budget, an explicit GO/NO-GO, and one bounded implementation PR
plan. It authorizes no implementer, deploy, flag flip, scope change, client
registration or live probe.

Evidence is pinned to mctl-academy main
`b52500b15219a04affd188068d96b7eefc46e7fb` (2026-12-04, release 0.1.124, the
version deployed in `labs`). Two facts at this SHA postdate the earlier
proposal for this issue (pinned at `0711204`) and change its conclusions.
First, Academy already ships one MCP App: the progress card
`ui://mctl-academy/progress` on `/mcp/me` (0.1.121). It is a hand-written,
self-contained HTML document with a hand-rolled postMessage bridge
(`server/academy/progress-widget.html`, `server/academy/progress-widget.mjs`),
and ChatGPT was observed drawing it live on 2026-12-04
(`docs/mcp-public-launch.md`, row `personal-chatgpt`). Second, both endpoints
now also serve protocol revision 2026-07-28 through the v2 server SDK
(`server/academy/mcp-protocol.mjs`, 0.1.124). Today `/mcp` serves exactly two
tools, no resources and no `_meta` (`server/academy/mcp.mjs:10-13`), and its
tests assert that (`tests/academy-mcp.test.mjs:67-76,124`,
`tests/academy-mcp-widget.test.mjs:88-92`,
`tests/academy-mcp-protocol.test.mjs:163-166`).

## User stories

- AS a learner in an MCP Apps host (ChatGPT, Claude) I WANT the catalog shown
  as an interactive card SO THAT I can open a course and come back without
  another model turn.
- AS a learner in a host without MCP Apps (Claude Code CLI, Codex CLI, any
  text-only client) I WANT the same tools to keep returning the same text and
  `structuredContent` SO THAT nothing regresses.
- AS the maintainer I WANT the App to be one self-contained, budgeted,
  reviewable HTML file that reaches no origin SO THAT it cannot leak requests
  to third parties and cannot grow without notice.
- AS the A2 pilot operator I WANT a conformance PoC, a host matrix and an
  OAuth re-consent test plan, with every live cell marked unverified SO THAT
  live checks can be authorized separately.

## Acceptance criteria (EARS)

Flag and backward compatibility
- WHILE `ACADEMY_MCP_APPS` is not exactly `on` THE SYSTEM SHALL serve `/mcp`
  exactly as at the pinned SHA: no `resources` capability, no `_meta` on any
  tool, `resources/list` refused, and the existing tests pass unmodified.
- WHILE `ACADEMY_MCP_APPS` is `on` THE SYSTEM SHALL expose exactly two tools on
  `/mcp`, `academy_catalog` and `academy_course`, with no dashboard tool, no
  prompt and no write tool.
- IF `ACADEMY_MCP_APPS` is `on` AND `ACADEMY_MCP` is not `on` THEN THE SYSTEM
  SHALL refuse to boot with an error naming both flags.
- WHILE `ACADEMY_MCP_APPS` has any value THE SYSTEM SHALL leave `/mcp/me`
  unchanged: its catalog tools carry no `_meta`, and its only resource is
  `ui://mctl-academy/progress`.

Server contract (both protocol eras: 2025-11-25 via SDK v1, 2026-07-28 via SDK v2)
- WHEN a client lists tools on `/mcp` with the flag on THE SYSTEM SHALL return
  `_meta: { ui: { resourceUri: "ui://academy/v1/app.html" } }` on both tools,
  with names, titles, descriptions, `inputSchema` and annotations unchanged.
- WHEN a client initializes `/mcp` with the flag on THE SYSTEM SHALL advertise
  the `resources` capability (on 2026-07-28 with `listChanged: false`, via
  `withoutListChanged` in `server/academy/mcp-protocol.mjs`).
- WHEN a client sends `resources/list` THE SYSTEM SHALL list exactly one
  resource, `ui://academy/v1/app.html`, with mimeType
  `text/html;profile=mcp-app`.
- WHEN a client reads `ui://academy/v1/app.html` THE SYSTEM SHALL return one
  `contents` entry with that URI, mimeType `text/html;profile=mcp-app`, the
  HTML as `text`, and `_meta.ui` equal to
  `{ prefersBorder: true, csp: { connectDomains: [], resourceDomains: [], frameDomains: [], baseUriDomains: [] } }`.
  The same `_meta` SHALL be on the `resources/list` entry.
- IF `resources/read` names any other URI THEN THE SYSTEM SHALL return a
  JSON-RPC error and no contents.
- WHEN either tool is called THE SYSTEM SHALL return the same bytes as with the
  flag off: `content[0].text` is `JSON.stringify(structuredContent)` and the
  typed `not_found` error is unchanged (`server/academy/mcp-result.mjs:13-27`).
  The result carries no new `_meta`.
- WHILE the flag is on THE SYSTEM SHALL apply every existing `/mcp` guard
  unchanged, including to `resources/list` and `resources/read`: exact path,
  POST only, credentials refused, Origin check, 60 requests/min rate limit,
  8 KiB body cap (`server/academy/mcp.mjs:107-148`).

View (the HTML App)
- WHILE the App is rendered THE SYSTEM SHALL load no external script, style,
  font, image or icon, open no network connection (no `fetch`, XHR, WebSocket,
  EventSource, `<link>`, `src=`, `url(`, `@import`), and use no `innerHTML`.
  Its only channel is `postMessage` with `window.parent`.
- WHEN the App starts THE SYSTEM SHALL send `ui/initialize` with
  `protocolVersion` `2026-01-26`, apply the host context, and send
  `ui/notifications/initialized`.
- WHEN the host delivers `ui/notifications/tool-result` THE SYSTEM SHALL route
  on the shape of `structuredContent`: `courses[]` renders the catalog view,
  an object with `id`, `domains` and `mock` renders the course view, and
  `error.code` or any unreadable shape renders an error view. An unreadable
  value is never shown as zero.
- WHEN the learner activates a course in the catalog view THE SYSTEM SHALL
  send `tools/call` for `academy_course` with `{ courseId }` to the host (the
  wire request behind the SDK's `app.callServerTool`) and render the result in
  the same card. No model turn is required.
- WHEN the learner activates "All courses" in the course view THE SYSTEM SHALL
  render the catalog from memory, or call `academy_catalog` through the host
  when no catalog is held.
- IF a `tools/call` is refused, fails, or returns `isError` THEN THE SYSTEM
  SHALL show a readable error with a retry control and keep the previous view
  reachable.
- IF the host tears the App down and mounts it again THEN THE SYSTEM SHALL
  rebuild the view from the tool result the host delivers to the new instance.
  It SHALL NOT assume that an unchanged resource URI preserves iframe state or
  in-card navigation.
- IF the host does not answer `ui/initialize` within 10 seconds, or refuses it,
  THEN THE SYSTEM SHALL show a static readable notice and send nothing else.
- WHILE the App is rendered THE SYSTEM SHALL be keyboard operable, use
  headings, lists and native buttons, announce view changes through a
  `role="status"` region, move focus to the new view heading after in-card
  navigation, and follow host light and dark themes.
- WHILE the App is rendered THE SYSTEM SHALL show no certification naming in
  its own static text (LEGAL.md); it shows only course text from the payload.
- WHEN the test suite runs THE SYSTEM SHALL fail if the App HTML exceeds
  40,960 bytes raw or 12,288 bytes gzip (level 9).

Planning deliverables for A2 (no live action)
- WHEN the implementation PR lands THE SYSTEM SHALL include a local synthetic
  conformance check that drives `initialize`, `tools/list`, `resources/list`,
  `resources/read` and direct `tools/call` over the official SDK clients in
  both protocol eras, and drives the App's `ui/initialize`, `tools/call`
  proxying, teardown and remount in a local reference host.
- WHEN the host matrix is written THE SYSTEM SHALL mark every live host cell
  `unverified` unless a live check was separately authorized and observed.

## Out of scope

- Any deploy, change to `mctl-gitops` (including setting `ACADEMY_MCP_APPS`),
  image tag bump, production probe, or credentialed request.
- UI on `/mcp/me`, any change to the progress card, practice or mock-exam UI,
  and any dashboard tool.
- Cloudflare MCP Portal passthrough of UI resources.
- Any OAuth, scope, consent or client-registration change. A2 re-consent tests
  are planned only.
- Live host checks (ChatGPT, Claude, Cursor, Grok, CLIs, workspace plans).
- `ui.domain`, `openai/outputTemplate` and other host-specific descriptors,
  directory listings, and display modes other than `inline`.
- Changes to the site CSP (`server/middleware/security-headers.mjs`): the App
  is delivered through `resources/read` into the host sandbox and is never
  framed from academy.mctl.ai.
- M0 #683 and #672, which stay independent.

## Open questions

- URI naming. The issue names `ui://academy/v1/app.html`; the existing card is
  `ui://mctl-academy/progress`. This proposal follows the issue. The reviewer
  may prefer `ui://mctl-academy/v1/app.html` for one namespace; it is a
  one-constant change before merge, never after a host has cached it.
- URI versioning rule. Proposed: bump the `v1` segment only on a breaking
  change to the view-tool contract, and identify bytes by a SHA-256 test
  fixture. mctl-api instead bumps the file name on each view change
  (`ui://mctl-stats/view-4.html`). If hosts are found to cache resource bytes
  by URI across releases (an A2 check), switch to per-change bumps.
- State after remount. The spec gives the view no guaranteed storage, so after
  a remount the card shows the originating tool's result, not the course the
  learner navigated to. Whether to persist navigation (for example through
  `ui/update-model-context`) is deferred to A2 evidence.
- Shared host egress and the rate limit. Hosts proxy `tools/call` from their
  own servers, so many learners may share one per-IP bucket (60/min). In-card
  navigation adds calls. The App caches the catalog and visited courses in
  memory; whether the limit needs a separate budget is an A2 measurement.
- Hosts that call from the browser. A host whose proxy sends an `Origin`
  header other than academy.mctl.ai would be refused 403 by the existing
  guard. No such host is known; A2 checks it. The guard is not relaxed here.
- "Workspace targets" in the issue is not defined. This proposal reads it as
  team/enterprise workspace plans of ChatGPT and Claude, where admins gate
  custom connectors. The owner should confirm.
- `openai/outputTemplate`. mctl-api emits it as a legacy ChatGPT alias; the
  Academy progress card does not and was still drawn by ChatGPT. Not added.
- Independent review of this proposal has not happened yet; it is a gate, not
  a result of this run.
