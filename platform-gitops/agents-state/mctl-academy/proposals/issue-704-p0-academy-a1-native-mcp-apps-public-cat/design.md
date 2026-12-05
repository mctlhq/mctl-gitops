# Design: issue-704-p0-academy-a1-native-mcp-apps-public-cat

Pinned evidence revision: mctl-academy main
`b52500b15219a04affd188068d96b7eefc46e7fb` (2026-12-04, release 0.1.124). All
`file:line` references are at that SHA.

## Current state

### Public route and tools
- `server/academy/mcp.mjs:10-13` (header): exactly two tools, "No resources,
  no prompts, no UI metadata". `registerCatalogTools(server, catalog)`
  (`:50-75`) registers `academy_catalog` (strict empty input, `:39`) and
  `academy_course` (`courseId` slug, `:40`). Both use `READ_ONLY` and have no
  `_meta`.
- `createAcademyMcpServer(catalog, Server = McpServer)` (`:81-85`) builds one
  server per request, for either SDK era.
- Guards in order (`:107-148`): exact path `/mcp` or `/mcp/`, POST only, any
  `Authorization` or `Cookie` refused, Origin absent or the site's own
  (loopback Host required when no base URL is configured), rate limit 60/min
  per IP (`:36-37`), body cap 8 KiB (`server/academy/mcp-guards.mjs:7`).
- Era routing (`:150-162`): a request claiming 2026-07-28 goes to
  `createModernMcp` (`server/academy/mcp-protocol.mjs:99-105`, SDK
  `@modelcontextprotocol/server` 2.4.0), everything else to the v1 SDK
  (`@modelcontextprotocol/sdk` 1.32.2) with a stateless JSON-response
  transport. `withoutListChanged` (`mcp-protocol.mjs:78-86`) already rewrites
  `resources` to `listChanged: false` when a resource is registered.
- `mountAcademyMcp` (`mcp.mjs:176-180`) mounts only on `ACADEMY_MCP === "on"`.
  `server/app.mjs:121` loads the catalog once at boot; `:149` mounts `/mcp`
  after `/mcp/me` (`:126`).
- Results: `server/academy/mcp-result.mjs:13-18` `ok()` sets
  `content[0].text = JSON.stringify(payload)` and `structuredContent = payload`;
  `typedError` (`:20-27`) returns `{ error: { code } }` with `isError`.
- Data: `server/academy/catalog.mjs:62-188`, a frozen allowlist projection,
  hash-checked at boot (`:69-79`). `listCourses()` (`:167-175`) returns
  `{ courses: [{ id, title, summary?, available, publishedQuestionCount }] }`;
  `getCourse()` (`:147-158`) adds `domains[{ id, title, weight,
  publishedQuestionCount }]` and `mock{ questionCount, timeLimitMinutes }`.
  `scripts/mcp-public-smoke.mjs:25-28` pins the same key sets.

### Existing MCP App in this repo (prior art; postdates the earlier proposal)
- `server/academy/progress-widget.mjs:10-36`: `PROGRESS_WIDGET_URI =
  "ui://mctl-academy/progress"`, `PROGRESS_WIDGET_MIME =
  "text/html;profile=mcp-app"`, `UI_META = { ui: { prefersBorder: true, csp:
  { connectDomains: [], resourceDomains: [] } } }` on both the registration and
  the `contents` entry. The HTML is read once at module load
  (`readFileSync`, `:19`).
- `server/academy/progress-tool.mjs:89` links it with
  `_meta: { ui: { resourceUri: PROGRESS_WIDGET_URI } }`.
- `server/academy/mcp-me.mjs:233-236` registers catalog tools, the widget and
  the progress tool on `/mcp/me` only.
- `server/academy/progress-widget.html` (328 lines): vanilla JS, no build step.
  Hand-rolled JSON-RPC over `postMessage` (`:157-163`), `ui/initialize` with
  `protocolVersion "2026-01-26"` (`:146,300-303`), host theme and CSS variables
  (`:245-256`), `ui/notifications/size-changed` via ResizeObserver
  (`:258-267`), source check `event.source !== window.parent` (`:270`),
  `ping` and `ui/resource-teardown` handling (`:281-289`), tool-input,
  tool-result and tool-cancelled (`:291-296`), `ui/open-link` only when
  `hostCapabilities.openLinks` (`:307-315`). It never calls a tool.
- Size, measured on the pinned file: 11,385 bytes raw, 3,535 bytes gzip -9.
- Tests: `tests/academy-mcp-widget.test.mjs:57-69` (MIME, empty CSP lists,
  static scan forbidding `<script src=`, `<link`, `@import`, `url(`, `fetch(`,
  `XMLHttpRequest`, `innerHTML`), `client/src/__tests__/progressWidget.test.ts`
  (vitest + jsdom: boots the HTML, drives the handshake and messages from a
  fake host, `:27-39`).
- Live evidence: `docs/mcp-public-launch.md`, row `personal-chatgpt`
  (2026-12-04): ChatGPT drew the progress card. This is the only observed
  MCP Apps rendering for Academy.

### Tests that encode "no UI on /mcp"
- `tests/academy-mcp.test.mjs:45-55` (`FORBIDDEN` includes `"ui://"` and
  `"_meta"`), `:67-68` (no `resources`/`prompts` capability), `:76`
  (`t._meta === undefined`), `:124` (`listResources()` rejects).
- `tests/academy-mcp-widget.test.mjs:88-92`: the anonymous server registers no
  resource.
- `tests/academy-mcp-protocol.test.mjs:163-166`: on `/mcp`, no tool has
  `_meta` (both eras).
These stay the flag-off contract and are not edited.

### Vue client and build
- `client/vite.config.ts`: one SPA entry, no single-file build.
- `client/index.html:43-51` loads Google Fonts and
  `https://ui.mctl.ai/0.21.0/*.css`; the site CSP allows those hosts
  (`server/middleware/security-headers.mjs:21-32`). `CourseView.vue` (812
  lines) imports `vue-router` and `@mctlhq/ui` (`:2-12`). None of it can run in
  an MCP App without external origins, so the Vue components are a visual
  reference only.

### Other MCTL MCP Apps (read via the GitHub API, not cloned)
- mctl-api `internal/mcp/stats.go:59-136` (main at read time): one embedded
  HTML, `ui://mctl-stats/view-4.html`, `text/html;profile=mcp-app`, resource
  `_meta.ui = { prefersBorder: true, csp: { connectDomains: [],
  resourceDomains: [], frameDomains: [] } }`, tool `_meta.ui.resourceUri` plus
  the legacy `openai/outputTemplate`. Its `statsview/view.html` hand-rolls the
  bridge too and refreshes through the host with `tools/call` (`:832-850`).
  Size: 65,867 bytes raw, 17,562 gzip -9. It bumps the URI file name per view
  change (`view-2` .. `view-4`).
- mctl-telegram `internal/mcpui/app.go`: `MIMEType =
  "text/html;profile=mcp-app"`; its `docs/plans/telegram-workspace.md` records
  zero allowed CSP domains and static `resources/read` bytes.
- So every MCTL MCP App is hand-written, self-contained and reaches no origin.
  None vendors `@modelcontextprotocol/ext-apps`.

### Upstream spec and SDK
- MCP Apps view protocol `2026-01-26` (the value the live card sends). The
  SDK's `App.callServerTool` sends JSON-RPC `tools/call` to the host, which
  proxies it to the server; a hand-rolled bridge sends the same message.
- `@modelcontextprotocol/ext-apps` is not a dependency (`package.json:30-44`).
  The earlier proposal recorded npm `latest` 2.0.4 with peer dependencies on
  the v2 SDK packages. Academy now has `@modelcontextprotocol/server` 2.4.0
  (`package.json:35`) for the modern era, but the v1 path still registers on
  SDK 1.32.2, so the `./server` helpers would serve only one era. This run did
  not re-fetch npm.

### Deployed state checked
- `mctl_get_service_status(team=labs, service=mctl-academy)`: ArgoCD
  `labs-mctl-academy` Healthy, Synced, updated 2026-12-05T01:00:08Z, imageTag
  `0.1.124`, host `academy.mctl.ai`, port 8080, base-service, database true.
  The deployed tag equals the pinned SHA's release.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`: tag `0.1.124`
  with digest `sha256:ff0609cc...`; `env` sets `ACADEMY_MCP: "on"`,
  `ACADEMY_MCP_AUTH: "on"`, `ACADEMY_MCP_CIMD: "on"`, and no
  `ACADEMY_MCP_APPS`. Hosts `academy.mctl.ai`, `labs-mctl-academy.mctl.ai`.
  Requests 200m/256Mi, limits 500m/512Mi.
- Not done, by mandate: no request to the live `/mcp`, no host check.

## Proposed solution

### Shape: one shared resource `ui://academy/v1/app.html`
Both tools link the same resource. The App routes on the payload shape:

| `structuredContent` | View |
|---|---|
| `{ courses: [...] }` (each entry readable) | catalog |
| `{ id, title, domains: [...], mock: {...} }` | course |
| `{ error: { code } }` or anything unreadable | error |

Navigation stays in one card. Catalog to course sends `tools/call`
`academy_course { courseId }` to the host; "All courses" renders the cached
catalog or sends `tools/call` `academy_catalog {}`. Results are cached in
memory per instance (catalog once, each visited course once), which keeps
in-card navigation off the shared per-IP rate limit where possible. No model
turn is needed for either direction.

The `v1` segment is the view-tool contract major. The bytes are pinned by a
SHA-256 test fixture, so any change to them is a reviewed diff.

Remount: the App keeps nothing across instances. On each mount it handshakes
and renders whatever tool result the host delivers, which is the originating
tool's result. In-card navigation is therefore not restored after a remount.
This is the tested behaviour; it is not left to URI identity.

Fallback and capability negotiation: the server is stateless (a fresh server
per request, `mcp.mjs:152-162`), so it cannot condition `tools/list` on the
client's `io.modelcontextprotocol/ui` capability from an earlier `initialize`.
Like the live progress card, `_meta` is sent to every client when the flag is
on. Hosts without MCP Apps ignore it and read `content[0].text`, which is
unchanged. The tool result itself never changes, so fallback is exact.

### Server changes (flag-gated, default off)
1. New `server/academy/mcp-app.mjs`, modelled on `progress-widget.mjs`:
   - `ACADEMY_APP_URI = "ui://academy/v1/app.html"`; reuse
     `PROGRESS_WIDGET_MIME` as `MCP_APP_MIME` (export it from one place).
   - `ACADEMY_APP_META = { ui: { prefersBorder: true, csp: { connectDomains:
     [], resourceDomains: [], frameDomains: [], baseUriDomains: [] } } }`.
   - HTML read once with `readFileSync` from `./academy-app.html`.
   - `registerAcademyApp(server)`: `registerResource("academy-app",
     ACADEMY_APP_URI, { title, description, mimeType, _meta }, read)`;
     `read` returns one `contents` entry with `uri`, `mimeType`, `text`,
     `_meta`. The SDK answers unknown URIs with a JSON-RPC error.
2. `server/academy/mcp.mjs`:
   - `registerCatalogTools(server, catalog, { appUri } = {})` adds
     `_meta: { ui: { resourceUri: appUri } }` to both tool configs only when
     `appUri` is given. Handlers, inputs and annotations are untouched.
     `mcp-me.mjs:235` keeps calling it without options.
   - `createAcademyMcpServer(catalog, Server, { apps = false } = {})`
     registers the resource and passes `appUri` when `apps` is true.
   - `createMcpRouter(catalog, { apps })` passes it to both eras (the modern
     builder at `:97` and the legacy one at `:152`).
   - `mountAcademyMcp(app, loadCatalog, env)` reads
     `env.ACADEMY_MCP_APPS === "on"` and throws when it is `on` while
     `ACADEMY_MCP` is not. Header comment `:10-13` is updated.
3. `server/academy/academy-app.html`: new, hand-written like
   `progress-widget.html`, no build step and no dependency. Contents:
   - The same bridge as the progress card (request/response map, source check,
     `ping`, `ui/resource-teardown`, theme and host CSS variables,
     size-changed), plus a 10-second `ui/initialize` timeout and a
     `callTool(name, args)` helper sending `tools/call`.
   - Strict readers for both payload shapes (every count an integer >= 0,
     every title a string), mirroring the progress card's `readable()`.
   - Catalog view: `<h1>`, a list of native `<button>` rows with title,
     summary, published question count, and "Not available yet" for
     `available: false` (still openable).
   - Course view: title, summary, published count, mock exam size and time,
     domain list with weight and published count, "All courses" button.
   - Error view: fixed text per code (`not_found` -> "That course was not
     found."), a Retry button that repeats the last call, and a way back.
   - "Open in Academy" via `ui/open-link` to
     `https://academy.mctl.ai/courses/<id>` only when the host declares
     `openLinks`, as in the progress card.
   - Accessibility: `role="status"` live region for loading and view changes,
     focus moved to the view `<h1>` after navigation, visible focus outline,
     `prefers-reduced-motion` respected, system fonts only, colours taken from
     host variables with local light/dark defaults.
   - Static text carries no certification naming.
4. Wiring in `server/app.mjs:149`: pass `process.env` as today; the flag is
   read inside `mountAcademyMcp`. `GET /api/mcp-status` is unchanged.

### Size budget
Measured on the pinned SHA (gzip -9): Academy progress card 11,385 raw /
3,535 gzip; mctl-api stats view 65,867 / 17,562. The catalog and course App
has two views and one more message type than the progress card, so roughly
twice its size is expected (about 20-25 KB raw, 6-8 KB gzip; an estimate, the
real number is recorded in the PR). Proposed hard budget, enforced by a test:
**raw <= 40,960 bytes, gzip -9 <= 12,288 bytes**. The PR records the measured
values in the conformance doc.

### Conformance PoC (local and synthetic only)
- Server side: a node test drives `/mcp` with flag on through the v1 SDK
  `Client` and the v2 client (`@modelcontextprotocol/client` 2.4.0, already a
  dev dependency): `initialize` / `server/discover`, `tools/list`,
  `resources/list`, `resources/read`, direct `tools/call`, unknown URI.
- View side: vitest + jsdom, booting `academy-app.html` exactly as
  `progressWidget.test.ts:27-39` does, with a fake host that answers
  `ui/initialize`, delivers tool-input and tool-result, and answers
  `tools/call` by invoking the real `createAcademyMcpServer` through the SDK.
  This proves catalog -> course -> catalog with zero model turns, error and
  retry, initialize timeout, teardown and remount.
- Optional, same PR only if cheap: a Playwright page under `e2e/` that frames
  the HTML in a `sandbox="allow-scripts"` `srcdoc` iframe (opaque origin) and
  repeats the navigation and remount checks in a real browser.
- `scripts/mcp-public-smoke.mjs` gains an opt-in `--apps` check (resource
  read, MIME, CSP lists). It keeps its loopback default; it is not run
  against production in A1.

### A2 host matrix (all cells unverified)
| Host | Expected | A1 status |
|---|---|---|
| ChatGPT web (custom connector, no auth) | card renders, in-card navigation | unverified |
| Claude (claude.ai web and desktop) | card renders, in-card navigation | unverified |
| Cursor | MCP Apps support unknown; text fallback at least | unverified |
| Grok Chat Web | unknown; text fallback at least | unverified |
| Grok Bot (X) | unknown; probably text only | unverified |
| Claude Code CLI, Codex CLI | text fallback, identical to today | unverified for the flag-on build |
| ChatGPT and Claude team/enterprise workspaces | admin-gated connectors; same as personal plans if allowed | unverified |

For each host A2 records: handshake seen, `prefersBorder` honoured, theme
applied, `tools/call` proxied with no `Origin` or with an allowed one,
remount behaviour, whether bytes are cached by URI across a release, and
egress IP sharing against the rate limit.

### A2 OAuth re-consent plan (no auth change in A1)
`/mcp` is anonymous and refuses credentials, so A1 cannot change any grant.
A2 tests, on `/mcp/me`, that a server release adding resources or tool `_meta`
on `/mcp`: (a) does not prompt re-consent on an existing ChatGPT or Claude
grant; (b) leaves the existing token working (progress returns the same
counts); (c) after revoke in Connected apps, reconnect requires consent again;
(d) a host that holds both connectors keeps them separate (the anonymous one
never sends a bearer). Each case is unverified until separately authorized.

### GO / NO-GO
- GO for one bounded, default-off implementation PR as specified in tasks.md,
  after independent review and fresh owner approval of this proposal.
- NO-GO for flipping `ACADEMY_MCP_APPS` in gitops, any deploy, or any live
  host check until A2 is separately authorized.
- Independent review: pending. This run is the author, not the reviewer.

## Alternatives

1. **Separate resources per tool** (`ui://academy/v1/catalog.html` and
   `ui://academy/v1/course.html`). Each tool would get a smaller, single-purpose
   view, but in-card navigation would need the catalog view to render the
   course anyway (a resource is fixed per tool call, not per navigation), so
   the course renderer would exist twice. Dropped: duplicated code and bytes,
   two resources to review and budget, no gain in isolation.
2. **Vue build plus the vendored ext-apps `App`** (the earlier proposal).
   Dropped: Vue runtime plus bridge is several times the budget above, the
   Academy Vue components depend on `vue-router` and CDN-hosted `@mctlhq/ui`
   styles that are forbidden inside the App, it adds a second Vite build and
   an artefact pipeline, and every MCTL App in production, including Academy's
   own live-verified card, already uses the hand-rolled bridge.
3. **No UI; improve text only.** Zero risk, but it does not meet A1 (in-card
   navigation, zero model turns) and gives A2 nothing to test.
4. **Enable the App on `/mcp/me` too.** The catalog tools there are the same
   code, but `/mcp/me` has its own approved contract
   (`tests/academy-mcp-widget.test.mjs:47-55`) and is outside A1. Deferred.

## Platform impact

- Migrations: none. No database access, no new env var in gitops.
- Backward compatibility: flag off is byte-identical; flag on changes only
  `tools/list` (`_meta`), `initialize` capabilities and the new resource. Tool
  results are unchanged, so text-only clients see the same answers.
- Resources: one ~20-40 KB string held in memory, read once at boot; each
  `resources/read` costs one rate-limit slot like any other `/mcp` request.
  In-card navigation adds at most one `tools/call` per uncached view.
- Risks and mitigations:
  - A host rejects or mis-renders the App: text fallback is unchanged and the
    flag can be turned off by `update-config`; A2 verifies before any flip.
  - Rate-limit exhaustion on shared host egress: in-memory caching; A2
    measures before any flip.
  - Hand-rolled bridge drift from the spec: pinned `protocolVersion`, tests
    against the message set used by both the progress card and mctl-api, and
    A2 live checks.
  - Content leak: the App renders only `structuredContent`, which is already
    the allowlisted projection; `FORBIDDEN` style checks run on the HTML too.
  - Release pipeline: `.html` under `server/academy/` is already shipped (the
    progress card is read the same way and `Dockerfile:31` copies `server/`
    whole), so no Dockerfile change is expected;
    the PR confirms it with the image smoke `scripts/ci-image-smoke.sh`.
