# Academy A1: native MCP App for the public catalog and course viewer

## Context

Issue mctlhq/mctl-academy#704 (parent epic #634, roadmap v1.2 / A1) asks for a
research-grade proposal: how the anonymous public MCP endpoint `/mcp` should
gain a native MCP App (the `io.modelcontextprotocol/ui` extension, Apps spec
`2026-01-26`). The App renders the two existing read-only tools,
`academy_catalog` and `academy_course`, as an interactive catalog and course
viewer inside a host such as ChatGPT or Claude. The learner should be able to
open a course from the catalog inside the same card, with no extra model turn.
Today `/mcp` serves exactly two tools and no resources, `_meta` or UI
(`server/academy/mcp.mjs:9-13`, pinned main
`0711204ca78809bb725fab169532a2b267bd83e1`). Its test suite asserts that
explicitly (`tests/academy-mcp.test.mjs:45-77,124`).

This matters for two reasons. MCP Apps is the presentation layer the MCP-first
epic targets: the #634 design, line 92, calls for immutable versioned
`ui://academy/...` resources and headless tools that always complete without
UI. A1 also establishes the conformance and budget contract that A2 (live host
pilots) depends on. The proposal covers the shape of one bounded
implementation PR behind a default-off flag, the contract tests, a
local/synthetic conformance PoC and the A2 host and OAuth test plan. It
starts no implementer, deploy, scope change, client registration or live probe.

## User stories

- AS a learner using an MCP host (ChatGPT, Claude) I WANT the course catalog
  shown as an interactive card SO THAT I can browse courses and open one
  without asking the model again.
- AS a learner whose host has no MCP Apps support I WANT the same tools to keep
  returning readable text and structured content SO THAT nothing regresses.
- AS the maintainer I WANT the UI to be a single self-contained, hash-pinned
  artefact with no external origin SO THAT it is reviewable, budgeted and
  cannot leak requests to third parties.
- AS the A2 pilot operator I WANT a written host matrix, a conformance PoC and
  an OAuth re-consent test plan SO THAT live checks can be authorized
  separately, with every result labelled unverified until then.

## Acceptance criteria (EARS)

Flag and backward compatibility
- WHILE `ACADEMY_MCP_APPS` is not exactly `on` THE SYSTEM SHALL serve `/mcp`
  byte-for-byte as today: no `resources` capability, no `_meta` on any tool,
  `resources/list` rejected, existing tests unchanged and passing.
- WHILE `ACADEMY_MCP_APPS` is `on` THE SYSTEM SHALL still expose exactly two
  tools, `academy_catalog` and `academy_course`, with no dashboard tool, no
  prompt and no write tool.
- IF `ACADEMY_MCP_APPS` is `on` AND `ACADEMY_MCP` is not `on` THEN THE SYSTEM
  SHALL refuse to boot with a clear error.
- IF `ACADEMY_MCP_APPS` is `on` AND the generated App artefact is missing, or
  its SHA-256 or byte size disagrees with its manifest, THEN THE SYSTEM SHALL
  refuse to boot. This is the same fail-closed rule as
  `server/academy/catalog.mjs:62-79`.
- WHILE `ACADEMY_MCP_APPS` is `on` THE SYSTEM SHALL leave the personal
  transport `/mcp/me` unchanged: no UI resource, no `_meta`.

Server contract
- WHEN a client sends `initialize` to `/mcp` with the flag on THE SYSTEM SHALL
  advertise `capabilities.resources` and the extension
  `io.modelcontextprotocol/ui`, unless SDK 1.32.2 cannot express an extension
  capability. In that case the implementer records the gap and the
  `resources` capability plus tool `_meta` stands alone (see Open questions).
- WHEN a client sends `tools/list` THE SYSTEM SHALL return, on both tools,
  `_meta.ui.resourceUri` equal to `ui://academy/v1/app.html`.
- WHEN a client sends `resources/list` THE SYSTEM SHALL list exactly one
  resource: `ui://academy/v1/app.html` with mimeType
  `text/html;profile=mcp-app`.
- WHEN a client sends `resources/read` for `ui://academy/v1/app.html` THE
  SYSTEM SHALL return one `contents` entry. That entry carries mimeType
  `text/html;profile=mcp-app`, the HTML as `text`, and `_meta.ui.csp` with
  empty `connectDomains`, `resourceDomains`, `frameDomains` and
  `baseUriDomains`.
- IF `resources/read` names any other URI THEN THE SYSTEM SHALL return a
  JSON-RPC error and no content.
- WHEN either tool is called THE SYSTEM SHALL return the same `content[0].text`
  (JSON text fallback) and `structuredContent` bytes as today
  (`server/academy/mcp-result.mjs:12-17`). The typed `not_found` error is
  unchanged.
- WHILE the flag is on THE SYSTEM SHALL keep every existing `/mcp` guard
  unchanged: POST only, credentials refused, Origin check, rate limit and
  8 KiB body cap (`server/academy/mcp.mjs:103-138`).

View (the HTML App)
- WHILE the App is rendered THE SYSTEM SHALL load no external script, style,
  font, image, icon or CDN. The HTML has no `http:`/`https:`/`//` URL in a
  `src`, `href`, `url()` or `@import`, and makes no `fetch`/XHR/WebSocket
  outside the host bridge.
- WHEN the host delivers the initial tool result (`ui/notifications/tool-result`)
  THE SYSTEM SHALL route on the shape of `structuredContent`. `courses[]`
  renders the catalog view, a course object renders the course view, and
  `error.code` renders an error view.
- WHEN the learner activates a course in the catalog view THE SYSTEM SHALL call
  `app.callServerTool({ name: "academy_course", arguments: { courseId } })` and
  render the course view in the same card. This needs no model turn.
- WHEN the learner activates "Back to catalog" THE SYSTEM SHALL return to the
  catalog view. It renders from in-memory state, or calls `academy_catalog`
  through `app.callServerTool` when no catalog is held.
- IF the host remounts the iframe THEN THE SYSTEM SHALL rebuild the view from
  the first tool-result the host delivers after the new `ui/initialize`. It
  never assumes that an unchanged resource URI preserves iframe state.
- IF a `callServerTool` call fails or returns `isError` THEN THE SYSTEM SHALL
  show a readable error with a retry control and keep the previous view
  reachable.
- IF the host does not complete `ui/initialize` THEN THE SYSTEM SHALL show a
  static, readable notice and make no network call.
- WHILE the App is rendered THE SYSTEM SHALL be keyboard operable, use semantic
  headings, lists and buttons, expose `aria-live` for view changes, and meet
  WCAG 2.2 AA contrast in light and dark host themes.
- WHILE the App is rendered THE SYSTEM SHALL show no certification naming
  beyond what the `structuredContent` contract already carries (LEGAL.md).
- WHEN the App artefact is built THE SYSTEM SHALL record its raw and gzip byte
  sizes. CI SHALL fail if raw exceeds 200 KiB or gzip exceeds 64 KiB. These
  proposed budgets are re-confirmed by the first measurement (task 2).

Planning deliverables (A2 inputs, no live action)
- WHEN the implementation PR lands THE SYSTEM SHALL include a local synthetic
  conformance PoC. The PoC drives `initialize`, `tools/list`,
  `resources/list`, `resources/read` and direct tool calls over the SDK
  client, and drives the View's `ui/initialize` and `tools/call` bridge in a
  local reference host page.
- WHEN the host matrix is written THE SYSTEM SHALL mark every live host result
  `unverified` unless a live check was separately authorized.

## Out of scope

- Any deploy, flag flip in `mctl-gitops`, image tag bump, or production probe.
- `/mcp/me` UI, personal progress UI, practice or mock-exam UI, and any
  dashboard tool.
- Cloudflare MCP Portal passthrough of UI resources.
- Any OAuth, scope or client-registration change. A2 OAuth re-consent tests
  are planned only.
- Live host checks (ChatGPT, Claude, Cursor, Grok, CLI, Workspace). They are
  planned as A2 and marked unverified.
- `ui.domain`, app entry points, directory or Verified listings, and A2UI.
- M0 #683 and #672. They stay independent of this work.
- Changes to the site CSP (`server/middleware/security-headers.mjs`). The App
  is delivered via `resources/read` into the host sandbox, never framed from
  academy.mctl.ai.

## Open questions

- SDK fit. `@modelcontextprotocol/ext-apps` on npm is `2.0.4` (`latest`
  dist-tag, fetched 2026-12-04). Its peer dependencies are
  `@modelcontextprotocol/server ^2.0.0` and `@modelcontextprotocol/core ^2.0.0`.
  Academy pins `@modelcontextprotocol/sdk 1.32.2` (`package.json:45`). The
  `./server` helpers (`registerAppTool`/`registerAppResource`) may not work
  with the v1 `McpServer`. Proposed: register the tool `_meta` and resource
  by hand with SDK v1 APIs, and vendor only the browser `App` (`app-with-deps`)
  or a hand-rolled bridge (decision in task 2 by measured size). Whether SDK
  1.32.2 can advertise `capabilities.extensions["io.modelcontextprotocol/ui"]`
  is unverified.
- GitHub release vs npm. #376 recorded ext-apps GitHub release `v2.1.0`. npm
  `latest` reads `2.0.4`. Which tag to pin is left to the implementer, and it
  must be recorded with a SHA-256.
- Vue or vanilla view. The epic (#634, E21) prefers Vue + `@mctlhq/ui`, but
  `@mctlhq/ui` styling loads from the `ui.mctl.ai` CDN (`client/index.html:49-51`,
  `Dockerfile:12-13`), which the App may not use. Proposed: Vue runtime with
  locally inlined CSS tokens, no CDN stylesheet, no web fonts. Fall back to
  vanilla TS if Vue breaks the gzip budget.
- Exact host behaviour on remount, theme variables, and whether ChatGPT also
  needs `openai/outputTemplate`. These are deferred to the A2 live matrix
  (unverified).
- Budget numbers (200 KiB raw / 64 KiB gzip) are a proposal. No
  `node_modules` was available in this run, so nothing was measured.
- Independent review of this proposal has not happened yet. It is a
  precondition of GO.
