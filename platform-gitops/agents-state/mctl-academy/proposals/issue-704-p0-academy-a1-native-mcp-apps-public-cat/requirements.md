# Academy A1: native MCP App for the public catalog and course viewer

> Amendment 2026-12-05: refreshed against mctl-academy main
> `b52500b` (release 0.1.124). Since the original pin (`0711204`, 0.1.119)
> main gained an MCP App on `/mcp/me` (academy#721,
> `server/academy/progress-widget.{mjs,html}`) and protocol revision
> 2026-07-28 served by a second SDK (academy#728,
> `server/academy/mcp-protocol.mjs`). Owner GO recorded in
> mctlhq/mctl-academy#634 (2026-12-05) authorizes implementing A1 in a
> working session, deploying it and enabling the flag after tests, review and
> smoke pass.

## Context

Issue mctlhq/mctl-academy#704 (parent epic #634, roadmap v1.2 / A1) asks for a
research-grade proposal: how the anonymous public MCP endpoint `/mcp` should
gain a native MCP App (the `io.modelcontextprotocol/ui` extension, Apps spec
`2026-01-26`). The App renders the two existing read-only tools,
`academy_catalog` and `academy_course`, as an interactive catalog and course
viewer inside a host such as ChatGPT or Claude. The learner should be able to
open a course from the catalog inside the same card, with no extra model turn.
Today `/mcp` serves exactly two tools and no resources, `_meta` or UI
(`server/academy/mcp.mjs` header, pinned main `b52500b`). Its test suite
asserts that explicitly (`tests/academy-mcp.test.mjs`).

This matters for two reasons. MCP Apps is the presentation layer the MCP-first
epic targets: the #634 design, line 92, calls for immutable versioned
`ui://academy/...` resources and headless tools that always complete without
UI. A1 also establishes the conformance and budget contract that A2 (live host
pilots) depends on. The proposal covers the shape of one bounded
implementation PR behind a default-off flag, the contract tests, a
local/synthetic conformance check and the A2 host and OAuth test plan. No
DevLoop implementer, scope change or client registration is part of it.

## User stories

- AS a learner using an MCP host (ChatGPT, Claude) I WANT the course catalog
  shown as an interactive card SO THAT I can browse courses and open one
  without asking the model again.
- AS a learner whose host has no MCP Apps support I WANT the same tools to keep
  returning readable text and structured content SO THAT nothing regresses.
- AS the maintainer I WANT the UI to be a single self-contained, reviewed
  source file with no external origin SO THAT it is reviewable, budgeted and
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
- THE SYSTEM SHALL read the App file once at module load, as
  `server/academy/progress-widget.mjs` does, so an image without it fails to
  boot whatever the flags say. The file is source: no manifest or hash.
- WHILE `ACADEMY_MCP_APPS` is `on` THE SYSTEM SHALL leave the personal
  transport `/mcp/me` unchanged: no UI resource, no `_meta`.

Server contract
- WHEN a client connects to `/mcp` with the flag on, in either protocol era
  (`initialize` up to 2025-11-25, or `server/discover` for 2026-07-28), THE
  SYSTEM SHALL advertise `capabilities.resources` without `listChanged` in the
  modern era. No extension capability is declared: the `/mcp/me` progress view
  is rendered by Claude and ChatGPT from the `resources` capability and tool
  `_meta` alone (observed live 2026-12-05).
- WHEN a client sends `tools/list` THE SYSTEM SHALL return, on both tools,
  `_meta.ui.resourceUri` equal to `ui://academy/v1/app.html`.
- WHEN a client sends `resources/list` THE SYSTEM SHALL list exactly one
  resource: `ui://academy/v1/app.html` with mimeType
  `text/html;profile=mcp-app`.
- WHEN a client sends `resources/read` for `ui://academy/v1/app.html` THE
  SYSTEM SHALL return one `contents` entry. That entry carries mimeType
  `text/html;profile=mcp-app`, the HTML as `text`, and `_meta.ui.csp` with
  empty `connectDomains` and `resourceDomains` (the shape already verified for
  the progress view). `frameDomains` and `baseUriDomains` are omitted, leaving
  the spec defaults (no frames; `base-uri 'self'`).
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
- WHEN the learner activates a course in the catalog view AND the host
  declared `hostCapabilities.serverTools` THE SYSTEM SHALL send `tools/call`
  `academy_course` with that `courseId` over the host bridge and render the
  course view in the same card. This needs no model turn.
- IF the host did not declare `serverTools` THEN THE SYSTEM SHALL render the
  list without navigation controls and say that a course can be opened by
  asking the assistant.
- WHEN the learner activates "Back to catalog" THE SYSTEM SHALL return to the
  catalog view. It renders from in-memory state, or calls `academy_catalog`
  through the bridge when no catalog is held. IF the host did not declare
  `serverTools` AND no catalog is held THEN no back control is shown.
- WHEN the learner activates a control THE SYSTEM SHALL send at most one
  `tools/call`, SHALL NOT retry by itself, and SHALL render a course already
  read in the card without a new call.
- WHILE the learner has not navigated in the card THE SYSTEM SHALL render any
  newer host-delivered tool result; afterwards it SHALL ignore host
  `tool-result` and `tool-cancelled` notifications, which can only echo its own
  call.
- IF `ui/initialize` succeeded, no result arrived within 10 seconds AND the
  host declared `serverTools` THEN THE SYSTEM SHALL offer a "Show courses"
  control.
- WHEN the host declared `openLinks` THE SYSTEM SHALL offer "Open in Academy",
  whose only targets are `https://academy.mctl.ai/` and
  `https://academy.mctl.ai/courses/<id>` with `<id>` matching the course slug
  pattern; otherwise it offers no such control.
- IF the host remounts the iframe THEN THE SYSTEM SHALL rebuild the view from
  the first tool-result the host delivers after the new `ui/initialize`. It
  never assumes that an unchanged resource URI preserves iframe state.
- IF a bridge `tools/call` fails or returns `isError` THEN THE SYSTEM SHALL
  show a readable error with a retry control and keep the previous view
  reachable.
- IF the host does not complete `ui/initialize` THEN THE SYSTEM SHALL show a
  static, readable notice and make no network call.
- WHILE the App is rendered THE SYSTEM SHALL be keyboard operable, use semantic
  headings, lists and buttons, expose `aria-live` for view changes, and meet
  WCAG 2.2 AA contrast in light and dark host themes.
- WHILE the App is rendered THE SYSTEM SHALL show no certification naming
  beyond what the `structuredContent` contract already carries (LEGAL.md).
- THE SYSTEM SHALL keep the App at or below 32 KiB raw and 10 KiB gzip,
  enforced by a server test that reads the shipped file.

Planning deliverables (A2 inputs, no live action)
- WHEN the implementation PR lands THE SYSTEM SHALL include a synthetic
  conformance check: server tests drive both protocol eras
  (`tools/list`, `resources/list`, `resources/read`, direct tool calls) and
  client tests drive the View's `ui/initialize` and `tools/call` bridge from a
  simulated host. `scripts/mcp-public-smoke.mjs` gains an `--apps on|off`
  expectation so that the deployed endpoint is checked either way.
- WHEN the host matrix is written THE SYSTEM SHALL mark every live host result
  `unverified` unless a live check was separately authorized.

## Out of scope

- `/mcp/me` changes of any kind, personal progress UI beyond what exists,
  practice or mock-exam UI, and any dashboard tool.
- Cloudflare MCP Portal passthrough of UI resources.
- Any OAuth, scope or client-registration change.
- Any change of rate limits, body caps or request guards.
- `ui.domain`, app entry points, directory or Verified listings, and A2UI.
- Changes to the site CSP (`server/middleware/security-headers.mjs`). The App
  is delivered via `resources/read` into the host sandbox, never framed from
  academy.mctl.ai.
- The full live host matrix (A2, #705).

## Open questions

- Anonymous `/mcp` is limited to 60 requests per minute per client IP, and
  hosts such as ChatGPT and Claude proxy calls from shared egress addresses.
  In-card navigation adds `tools/call` and `resources/read` traffic to that
  bucket. A1 does not change the limit; A2 records whether it is observed.
- Exact host behaviour on remount and whether each host declares
  `serverTools`: observed in A2.
