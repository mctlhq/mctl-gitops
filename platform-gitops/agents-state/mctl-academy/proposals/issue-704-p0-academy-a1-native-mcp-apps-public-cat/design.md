# Design: issue-704-p0-academy-a1-native-mcp-apps-public-cat

Pinned evidence revision: mctl-academy main `b52500b` (release 0.1.124,
2026-12-05). This revision replaces the design pinned at `0711204`.

## What changed on main since the original pin

- `/mcp/me` already serves an MCP App: `server/academy/progress-widget.mjs`
  registers `ui://mctl-academy/progress`
  (`text/html;profile=mcp-app`, `_meta.ui.csp` with empty `connectDomains` and
  `resourceDomains`, `prefersBorder`), and `progress-widget.html` is a single
  hand-written document with inline CSS and JS and its own JSON-RPC bridge
  (`ui/initialize` with protocol `2026-01-26`, `tool-input`, `tool-result`,
  `tool-cancelled`, `host-context-changed`, `ping`, `ui/resource-teardown`,
  `size-changed`, `ui/open-link`). Tests:
  `tests/academy-mcp-widget.test.mjs`,
  `client/src/__tests__/progressWidget.test.ts`.
- That view was observed rendering in both Claude and ChatGPT against
  production on 2026-12-05 (through `academy_get_progress`). No extension
  capability, `ui.domain` or `openai/outputTemplate` was needed.
- `server/academy/mcp-protocol.mjs` serves protocol 2026-07-28 with
  `@modelcontextprotocol/server` 2.4.0 next to the v1 SDK 1.32.2. Registration
  code is shared: `createAcademyMcpServer(catalog, Server)` builds either
  class. `withoutListChanged` already covers `resources`.

## Current state of `/mcp`

- `server/academy/mcp.mjs`: exactly two tools registered by
  `registerCatalogTools`, shared with `/mcp/me`
  (`server/academy/mcp-me.mjs`). No resources, no `_meta`.
- Guards (`createMcpRouter`): exact path, POST only, `Authorization`/`Cookie`
  refused, Origin check, 60/min rate limit, 8 KiB body cap. They run before
  the era routing.
- `mountAcademyMcp` mounts only when `ACADEMY_MCP === "on"`.
- Results (`mcp-result.mjs`): `content[0].text` is the JSON of
  `structuredContent`.
- Production values (`platform-gitops/services/labs/mctl-academy/values.yaml`):
  `ACADEMY_MCP`, `ACADEMY_MCP_AUTH`, `ACADEMY_MCP_CIMD` are `"on"`; there is no
  `ACADEMY_MCP_APPS`.

## Decision 1: one shared resource `ui://academy/v1/app.html`

Both public tools carry `_meta.ui.resourceUri = "ui://academy/v1/app.html"`.
The View routes on the shape of the tool result:

| `structuredContent` shape | View |
|---|---|
| `{ courses: [...] }` | catalog list |
| `{ id, title, domains, mock, ... }` | course detail |
| `{ error: { code } }`, `isError`, or any other shape | error with back/retry |

An unreadable payload is shown as unreadable, never as an empty catalog or a
zero count. `v1` is the View/tool contract major; a breaking change gets `v2`.
The View keeps no state it relies on across mounts: after a remount it renders
from the tool result the host delivers.

## Decision 2: reuse the proven hand-written view pattern

The View is `server/academy/catalog-widget.html`, a single hand-written HTML
document in the same shape as `progress-widget.html`: inline CSS and JS, the
same bridge, `textContent` only, no `innerHTML`, no external URL. The one new
bridge message is the request `tools/call`, used only when the host declared
`hostCapabilities.serverTools`.

This deviates from the epic's Vue preference (#634 E21) and from vendoring
`ext-apps/app-with-deps` (#376 option C, which allows a hand-rolled bridge with
written justification). Justification:

- the bridge is already in production on `/mcp/me` and observed working in two
  hosts;
- no new runtime or build dependency, no vendored minified code, no extra Vite
  build and Dockerfile step, the reviewed file is the shipped file;
- `@mctlhq/ui` styling comes from the `ui.mctl.ai` CDN, which an MCP App may
  not load, so a Vue view could not reuse the site's components anyway;
- the view is two screens of static public data.

`progress-widget.html` is not modified. The bridge code is duplicated rather
than extracted, so that `/mcp/me` stays byte-identical; extracting it is a
follow-up once a third view exists (A3/A5).

## Server changes

1. `server/academy/catalog-widget.mjs` (new): `CATALOG_APP_URI`,
   `registerCatalogWidget(server)`; reads the HTML once at module load (a
   missing file is a boot failure, as for the progress view).
2. `server/academy/mcp.mjs`: `registerCatalogTools(server, catalog, { appUri })`
   adds `_meta: { ui: { resourceUri: appUri } }` only when given.
   `createAcademyMcpServer(catalog, Server, { apps })` registers the resource
   and passes `appUri` when `apps` is true. `createMcpRouter(catalog, { apps })`
   threads it through both eras. `mountAcademyMcp` sets
   `apps = env.ACADEMY_MCP_APPS === "on"`.
3. `ACADEMY_MCP_APPS=on` without `ACADEMY_MCP=on` is a fatal boot error:
   `mountAcademyMcp` throws on its early-return path, into the existing fatal
   `catch` of `server/app.mjs`.
4. `/mcp/me` keeps calling `registerCatalogTools` without options.
5. No Dockerfile change: `server/` is copied whole. No manifest or hash: the
   file is source, covered by review and by the image digest, like the progress
   view.

## View behaviour

- Catalog: heading, one entry per course with title, summary, published
  question count; an unavailable course is labelled "Coming soon" and is still
  openable.
- Course: title, summary, domains with weight and published question count,
  mock size and time limit, and a note that counts are of published practice
  questions and not exam readiness.
- Navigation: course buttons and "Back to catalog"; while a call is in flight
  the controls are disabled; one view at a time, `aria-live` status, focus moves
  to the new heading after a user-initiated change.
- Until the learner navigates, a newer host-delivered result replaces the view.
  After that, host `tool-result` and `tool-cancelled` notifications are ignored:
  the spec allows a host to echo an app-initiated call, and a late echo must not
  move or unfocus the card. A late bridge response for a superseded request is
  ignored.
- One call per activation, no automatic retry, courses already read are reused.
- `ui/initialize` unanswered for 10 s shows a readable notice; a connected card
  with no result for 10 s offers "Show courses" when `serverTools` exists.
- "Open in Academy" only when `openLinks` is declared, to
  `https://academy.mctl.ai/` followed by the validated course id route.

## Budget

At most 32 KiB raw and 10 KiB gzip (the progress view is the reference; both
numbers are asserted by a server test).

## Tests

Server (`tests/academy-mcp-apps.test.mjs`, added to `test:server`), for both
protocol eras: flag off unchanged (existing suites untouched); flag on gives
exactly two tools with `_meta.ui.resourceUri`, unchanged annotations and input
schemas; exactly one resource with the MIME and CSP; unknown URI is an error;
tool results byte-identical between flag off and on; static scan of the HTML
(no `<script src`, `<link`, `@import`, `url(`, `fetch(`, `XMLHttpRequest`,
`WebSocket`, `innerHTML`); size budget; guards unchanged with the flag on;
`/mcp/me` unchanged; boot refusal.

Client (`client/src/__tests__/catalogWidget.test.ts`, same harness as
`progressWidget.test.ts`): handshake, routing by shape, navigation through
`tools/call` and back, no navigation without `serverTools`, error and retry,
unreadable payload, remount, foreign message source ignored, titles rendered as
text.

Client tests also cover `openLinks` gating and the exact URLs, the live status
region, heading focus, native buttons, handshake silence, cancellation and
teardown with a call in flight. Colours come from host theme variables with
`light-dark()` defaults shared with the progress view.

Smoke: `scripts/mcp-public-smoke.mjs <url> --apps on|off --personal on|off`
(both default off). The current script expects the personal side off and cannot
pass against production, so `--personal on` (PRM, AS metadata and consent page
200, `/mcp/me` 405/401) is part of A1. Both protocol eras are checked.

A Playwright reference host with a cross-origin sandbox is dropped from A1: the
client harness exercises the bridge, and the real sandbox is exercised in A2
against live hosts.

## Rate limit

Anonymous `/mcp` allows 60 requests per minute per `cf-connecting-ip` and is
not changed. Hosts call from shared addresses, and the view adds
`resources/read` and in-card calls. The rule above (one call per activation,
reuse) bounds the view's share; `[rate-limit] rejected POST /mcp` appearing
after enablement is a rollback trigger.

## Capability negotiation

The endpoint is stateless, so client capabilities from `initialize` are not
available on later requests; tool `_meta` is always sent when the flag is on and
hosts without Apps ignore it (observed with the progress view).

## GO / NO-GO

GO for the one implementation PR under the owner GO of 2026-12-05, default off.
GO to enable the flag only after: this review is addressed, tests and Claude
review pass, release and deploy smoke pass with the flag off. NO-GO to keep it
on if a rollback trigger fires. The deviation from the epic's Vue preference is
listed for the owner in the final report.

## A2 inputs

`docs/mcp-apps-conformance.md`: pinned spec revision, sizes, host matrix
(ChatGPT, Claude, Claude Code CLI, Codex CLI, Cursor, Grok Chat Web, Grok Bot,
MCTL Workspace) with every live cell `NOT_RUN` until observed, and the OAuth
re-consent test-case table (planning only). The mctl-telegram and mctl-stats
prototypes recorded in the previous revision of this design (via .github#376)
are superseded as references by the in-repo progress view.

## Alternatives

1. Two resources (catalog and course): navigation inside one card would need a
   model turn. Dropped.
2. Vue view with vendored `app-with-deps`: adds a build pipeline, a vendored
   bundle and about 40-70 KiB gzip for two static screens, and still cannot use
   the CDN theme. Dropped for A1; revisit with A5.
3. `ext-apps` `./server` helpers: peer dependency on SDK v2 only, while the
   legacy era is served by v1. Dropped.
4. Framing the SPA: conflicts with `frame-ancestors 'none'` and needs external
   origins. Dropped.

## Platform impact and rollback

No migration, no database, no outbound call, no auth change. Rollback of the
feature: remove `ACADEMY_MCP_APPS` (or set it to `"off"`) in mctl-gitops
values; `/mcp` returns to the current contract. Rollback of the image: previous
tag and digest. Hosts may cache tool metadata or the resource by URI; after a
rollback a cached card keeps working against the unchanged tools, and a host
that re-reads the resource gets an error instead of the card.
