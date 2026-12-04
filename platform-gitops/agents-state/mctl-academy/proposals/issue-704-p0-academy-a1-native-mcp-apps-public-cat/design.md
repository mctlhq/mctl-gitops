# Design: issue-704-p0-academy-a1-native-mcp-apps-public-cat

Pinned evidence revision: mctl-academy main
`0711204ca78809bb725fab169532a2b267bd83e1` (2026-12-04). All `file:line`
references below are at that SHA.

## Current state

### Public MCP route and tools
- `server/academy/mcp.mjs:9-13`: the header says "Exactly two tools ... No
  resources, no prompts, no UI metadata". The two tools are registered by
  `registerCatalogTools` (`:48-73`): `academy_catalog` (strict empty input)
  and `academy_course` (`courseId` slug, `COURSE_ID_PATTERN`). Both use the
  `READ_ONLY` annotations and have no `_meta`.
- `createAcademyMcpServer` (`:78-82`) builds `new McpServer({ name: "mctl-academy", version: "0.1.0" })`
  per request. The transport is stateless Streamable HTTP with
  `enableJsonResponse` (`:146-156`).
- Guards, in order (`:103-138`): exact path only, POST only, any
  `Authorization`/`Cookie` refused, an Origin that is absent or the site's own,
  a rate limit of 60/min, and an 8 KiB body cap (`mcp-guards.mjs:4`).
- `mountAcademyMcp` (`:170-174`) mounts only when `ACADEMY_MCP === "on"`.
  `server/app.mjs:121` loads the catalog once, and `:149` mounts `/mcp` after
  `/mcp/me` (`:125-148`).
- `registerCatalogTools` is shared with the personal transport
  (`server/academy/mcp-me.mjs:28,210-213`), so any change to it also reaches
  `/mcp/me` unless it is parameterized.
- Results: `server/academy/mcp-result.mjs:12-17` `ok()` returns
  `content[0].text = JSON.stringify(payload)` plus
  `structuredContent = payload`. `typedError` returns `{error:{code}}` with
  `isError`. Both transports emit identical bytes.
- Data: `server/academy/catalog.mjs:62-188` gives a frozen projection with
  hash-checked inputs from `server/generated/` (manifest sha256 + bytes,
  `:70-79`), fail closed at boot. `listCourses()` returns
  `{courses:[{id,title,summary?,available,publishedQuestionCount}]}`.
  `getCourse()` adds `domains[{id,title,weight,publishedQuestionCount}]` and
  `mock{questionCount,timeLimitMinutes}`.
- SDK: `@modelcontextprotocol/sdk` `1.32.2`, zod `4.6.7` (`package.json:45,57`).
  There is no `@modelcontextprotocol/ext-apps` dependency.

### Tests and guards that encode "no UI"
- `tests/academy-mcp.test.mjs:45-56` `FORBIDDEN` includes `"ui://"` and
  `"_meta"`. `:65-68` asserts `caps.resources === undefined`. `:76` asserts
  `t._meta === undefined`. `:124` asserts `listResources()` rejects. These
  remain the flag-off contract.
- `scripts/mcp-public-smoke.mjs:23-29` holds the exact key allowlists of the
  public projection (keys of `structuredContent`). They must stay valid.

### Vue client and build
- `client/package.json`: Vue 3.5, vue-router 4, `@mctlhq/ui` 0.21.0, Vite 6.
  `client/vite.config.ts` has a single entry and no multi-page or single-file
  build.
- Theme: `client/index.html:43-51` loads Google Fonts and
  `https://ui.mctl.ai/0.21.0/{mctl,global,site}.css`. The `Dockerfile:12-13`
  comment says "theme CSS comes from the ui.mctl.ai CDN". The site CSP
  allow-lists those hosts (`server/middleware/security-headers.mjs:21-32`).
  None of this can be reused inside an MCP App without violating "no external
  CDN/fonts/styles".
- Reusable presentation ideas: `client/src/components/CourseCard.vue` (162
  lines, imports `MButton/MCard/MPill` from `@mctlhq/ui` and `RouterLink`) and
  `DomainBar.vue` (90 lines). The markup and semantics can be ported. The
  components cannot be imported as-is, because of the router and CDN-styled
  `@mctlhq/ui` dependencies.
- `Dockerfile:15-17,46` runs the content bundle build, then the client build,
  and the runner copies `server/generated` and `client/dist`.

### Existing MCTL MCP Apps (from gitops proposals; source repos not cloned in this run)
- mctl-telegram prototype (as recorded in
  `agents-state/.github/proposals/issue-376-.../design.md:65-90`):
  `ExtensionID "io.modelcontextprotocol/ui"`, `ResourceURI "ui://mctl-telegram/triage"`,
  `MIMEType "text/html;profile=mcp-app"`, one embedded HTML constant with a
  recorded SHA-256, and `WithExtensions(...)` + `AddResource(...)`.
- mctl-stats: the mctl MCP tool `mctl_stats_dashboard` describes its view as
  `ui://mctl-stats/view-3.html`, with `structuredContent` matching the view and
  a text summary for non-UI clients. This is the same "structured + text
  fallback + single html view" pattern proposed here.
- #376 option C (`design.md:321`): product-local code against a shared
  contract. It vendors the pinned official `App` browser build (`app-with-deps`)
  and allows a hand-rolled bridge only with written justification.

### Upstream spec / SDK
- Apps spec `2026-01-26` (via #376 rev. 3, `design.md:112-140`): `ui.csp`
  omitted means a restrictive default; `ui.domain` is host-specific (Claude:
  SHA-256 of the server URL plus `.claudemcpcontent.com`; a wrong value makes
  Claude show an error); Host and Sandbox MUST have different origins;
  `app.callServerTool` needs no prompt in Claude.
- npm `@modelcontextprotocol/ext-apps` `latest` = `2.0.4` (fetched
  2026-12-04), exports `.`, `./app-with-deps`, `./server`, `./app-bridge`,
  `./schema.json`. Peer dependencies are `@modelcontextprotocol/server|core|client ^2.0.0`
  and zod `^4.2.0`. #376 recorded GitHub release `v2.1.0`. The SDK v2 peer
  dependency makes the `./server` helpers a poor fit for Academy's SDK
  1.32.2 (unverified at runtime).

### Deployed state checked
- `mctl_get_service_status(team=labs, service=academy)`: "ArgoCD application
  not found: labs-academy". The service name is wrong, so this is not evidence
  of absence.
- `mctl_get_service_status(team=labs, service=mctl-academy)`: ArgoCD
  `labs-mctl-academy` Healthy/Synced at 2026-12-04T16:42:09Z, imageTag
  `0.1.119`, host `academy.mctl.ai`, port 8080, base-service, hasDatabase true.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml:6-9,35-38`: tag
  `0.1.119` with a pinned digest, and `env` sets `ACADEMY_MCP: "on"`,
  `ACADEMY_MCP_AUTH: "on"`, `ACADEMY_MCP_CIMD: "on"`. There is no
  `ACADEMY_MCP_APPS`. Ingress hosts are `academy.mctl.ai` and
  `labs-mctl-academy.mctl.ai`. Resources are 200m/256Mi requests and
  500m/512Mi limits.
- Not done, by mandate: no call to the live `/mcp` and no host check.

## Proposed solution

### Shape decision: one shared resource `ui://academy/v1/app.html`
One self-contained HTML App serves both tools. Both tools carry
`_meta.ui.resourceUri = "ui://academy/v1/app.html"`. The View routes on the
shape of the initial tool result:

| `structuredContent` shape | View |
|---|---|
| `{ courses: [...] }` | catalog list |
| `{ id, title, domains, mock, ... }` | course detail |
| `{ error: { code } }` | error with retry/back |

Navigation happens inside one active card. Catalog to course is
`app.callServerTool({name:"academy_course", arguments:{courseId}})`. Back is
in-memory, or `callServerTool("academy_catalog")` when the card started on a
course. There are zero mandatory model turns. The `v1` path segment is the
View-contract major. A breaking change to the View-tool contract gets `v2`.
Byte changes within v1 are tracked by the manifest digest, not by the URI.
This follows the immutable/versioned rule of #634 (`design.md:92`) without
one URI per release, which would invalidate host caches on every content-free
release. That choice is recorded as an open question for review.

Remount: the View keeps no state that it relies on across mounts. On every
`ui/initialize` it renders from the first `tool-result` the host delivers. Its
in-memory history (catalog cache, current course) is an optimisation only. A
test simulates teardown and remount in the reference host and asserts that
the view is rebuilt from the delivered result.

### Server changes (small, flag-gated)
1. `server/academy/mcp-app.mjs` (new):
   - `MCP_APP_URI = "ui://academy/v1/app.html"` and
     `MCP_APP_MIME = "text/html;profile=mcp-app"`.
   - `loadMcpApp(dir)` reads `server/generated/mcp-app.html` and
     `mcp-app.manifest.json` (`{schema_version:1, sha256, bytes, gzipBytes}`),
     verifies them like `catalog.mjs:70-79`, and returns a frozen
     `{ html, sha256 }`. Any mismatch throws at boot.
   - `registerMcpAppResource(server, app)` uses
     `server.registerResource("academy-app", MCP_APP_URI, { mimeType, title }, read)`.
     `read` returns
     `{contents:[{uri, mimeType, text: html, _meta:{ui:{csp:{connectDomains:[],resourceDomains:[],frameDomains:[],baseUriDomains:[]}, prefersBorder:true}}}]}`.
     There is no `ui.domain` (host-specific; A2).
   - The extension capability is declared with the SDK v1 mechanism if one
     exists (`capabilities.extensions`, or the `experimental` fallback only if
     the spec allows it). This is verified in task 3.
2. `server/academy/mcp.mjs`:
   - `registerCatalogTools(server, catalog, { appUri } = {})` adds
     `_meta: { ui: { resourceUri: appUri } }` to both tool configs only when
     `appUri` is given. Handlers, inputs, annotations and results are
     untouched. `/mcp/me` calls it without `appUri`, so it is unchanged.
   - `createAcademyMcpServer(catalog, app?)` registers the resource and passes
     `appUri` only when `app` is set.
   - `mountAcademyMcp(app, loadCatalog, env, loadApp = loadMcpApp)` loads the
     App only when `env.ACADEMY_MCP_APPS === "on"`, and throws when
     `ACADEMY_MCP_APPS` is on but `ACADEMY_MCP` is off. The header comment
     `:9-13` is updated to describe the flag.
   - The guards are not touched. The resource read goes through the same
     POST/credentials/Origin/rate/body-cap path.
3. `server/app.mjs:149`: no logic change beyond the boot-time error message
   path. `mountAcademyMcp` already throws into the fatal `catch` at `:150-153`.
4. `GET /api/mcp-status` (`app.mjs:181-184`) stays unchanged. Exposing an
   `apps` flag is optional and not needed for A1.

### View build (self-contained shell)
- Source: `client/mcp-app/` with `index.html`, `main.ts`, `App.vue`,
  `CatalogView.vue`, `CourseView.vue`, `ErrorView.vue` and `app.css`. It uses
  no vue-router (a two-state in-memory router), no `@mctlhq/ui` import, no CDN
  CSS, no web fonts (system font stack), and inline SVG only for icons. The
  markup ports the semantics of `CourseCard.vue`/`DomainBar.vue`. The bridge
  comes from the vendored `@modelcontextprotocol/ext-apps/app-with-deps` at a
  pinned version with its SHA-256 recorded (option C of #376). A hand-rolled
  bridge is allowed only if task 2 shows the vendored build breaks the budget,
  and it must pass the same reference-host fixture.
- Build: `client/vite.mcp-app.config.ts` produces one HTML file. All JS and
  CSS are inlined by a small local post-build step, `scripts/build-mcp-app.mjs`.
  That step inlines the emitted asset files into the HTML, writes
  `server/generated/mcp-app.html` and its manifest (sha256, bytes, gzipBytes),
  and fails if any external URL remains or the budget is exceeded. It adds no
  new runtime dependency. A Vite single-file plugin is the alternative if
  review prefers it.
- `client/package.json` gains `build:mcp-app`. `Dockerfile:17` runs it after
  the client build. `server/generated` is already copied (`Dockerfile:46`).
  The output lives outside `client/dist`, so the site never serves it
  statically.
- Theme: the View reads host CSS variables when provided (`ui/initialize`
  `hostContext.styles`/`theme`), with local light/dark defaults. Display
  mode is inline only.

### Budget (proposed, to be confirmed by measurement)
Nothing could be measured in this run (no `node_modules`). Rough expectation:
Vue runtime-only about 25 KiB gzip, ext-apps `app-with-deps` (bundles zod
schemas) estimated 30-50 KiB gzip, app code and CSS under 10 KiB gzip.
Proposed CI gate: **raw <= 200 KiB, gzip <= 64 KiB**. Task 2 measures
`app-with-deps` alone and the full Vue build. If gzip exceeds 64 KiB, the
order of fallback is: (a) a vanilla TS View with the vendored bridge, then
(b) a hand-rolled bridge with written justification. Raising the budget needs
owner sign-off in the PR.

### Contract tests (new `tests/academy-mcp-apps.test.mjs`, added to `test:server`)
- Metadata: with the flag on, both tools have
  `_meta.ui.resourceUri === MCP_APP_URI`. Tool names are exactly the two.
  Annotations and `inputSchema` are unchanged.
- Resource: `resources/list` has exactly one entry, with the expected URI and
  MIME. `resources/read` returns that MIME and the HTML with the manifest
  sha256. An unknown URI is an error.
- CSP and external dependencies: `_meta.ui.csp` domain lists are empty. A
  static scan of the HTML finds no `https?://` or `//` in
  `src|href|url(|@import`, no `<link rel=stylesheet|preconnect>`, no `<script src>`,
  and no `fetch(`/`XMLHttpRequest`/`WebSocket` outside the vendored bridge
  (allowlisted by hash).
- Fallback: tool results are byte-identical between flag off and on. The
  `content[0].text` parse equals `structuredContent`. `not_found` is unchanged.
- Flag-off: the existing `tests/academy-mcp.test.mjs` keeps passing untouched,
  and a new assertion confirms `/mcp/me` tools still have no `_meta`.
- Boot: flag on with a missing or tampered artefact throws. `ACADEMY_MCP_APPS=on`
  with `ACADEMY_MCP` off throws.
- Guards: credentials, Origin, method, rate and body-cap tests are re-run
  against a flag-on router (parameterize the existing guard tests).
- View (vitest + jsdom, client): routing by payload shape, navigation via a
  mocked `callServerTool`, the error and retry view, the remount rebuild,
  keyboard focus order, `aria-live` announcements, and no certification
  strings.
- Reference host (Playwright, `playwright.client.config.ts`): a local page
  that frames the generated HTML in a sandboxed iframe with a different
  origin. The page implements `ui/initialize`, `tool-result` delivery and
  `tools/call` proxying to an in-process `/mcp`. It asserts navigation with
  zero model turns, teardown/remount restore, and an axe-core scan if it is
  already available; otherwise a manual checklist.

### Conformance PoC and A2 plan (documentation, `docs/mcp-apps-conformance.md`)
- Synthetic script `scripts/mcp-apps-conformance.mjs` (local only, default
  `http://localhost:8080`, never production without a separate GO). It runs
  `initialize` (with and without the client UI extension capability), then
  `tools/list`, `resources/list`, `resources/read`, a direct `tools/call` for
  both tools, the MIME/CSP/digest checks and the fallback check (a client
  without the UI capability still gets text and structured content).
- Host matrix (all live cells `unverified`): ChatGPT and Claude (priority),
  Cursor, Grok Chat Web vs Grok Bot connectors, CLI clients (Claude Code,
  Codex), and Workspace targets. Columns: renders App, `callServerTool`
  without prompt, remount behaviour, theme variables, `ui.domain` need,
  fallback rendering, and negotiated protocol version. Direct `/mcp` only.
  The Cloudflare MCP Portal is out of scope.
- OAuth re-consent plan (A2, no auth change in A1): whether adding a UI
  resource to `/mcp/me` later changes consent text or scope. Test cases are
  an existing grant before and after a resource is added, revoke and
  re-consent via ConnectedApps, and refresh after a tool `_meta` change. Each
  is written as a test-case table only.

### GO/NO-GO
**GO (conditional)** for one bounded implementation PR. It is default-off,
read-only, has no deploy and no gitops change. The conditions are:
(1) independent review of this proposal; (2) the task 2 measurement fits the
budget or the owner signs off a revised one; (3) task 3 confirms how SDK
1.32.2 declares the extension capability (or documents the gap); (4) fresh,
digest-bound owner approval. Live host verification is **NO-GO** until A2 is
separately authorized. Turning the flag on in production is a separate owner
decision.

## Alternatives

1. **Two resources, `ui://academy/v1/catalog.html` and `.../course.html`.**
   Each view gets a smaller bundle, but catalog-to-course navigation inside
   one card would need the host to swap the resource (not in the spec) or the
   model to call `academy_course` (a mandatory model turn). That doubles the
   bundle, budget and CSP review surface. Dropped.
2. **ext-apps `./server` helpers (`registerAppTool`/`registerAppResource`).**
   They generate per-host metadata, but their peer dependency is
   `@modelcontextprotocol/server ^2`, while Academy uses SDK v1 `1.32.2`. An
   SDK major upgrade is out of A1's bounded scope and touches `/mcp/me`
   OAuth. Dropped for A1. It can be revisited after an SDK v2 migration.
3. **Serve the full SPA (or a route of it) in the App via an iframe of
   academy.mctl.ai.** This needs `frameDomains`/`connectDomains`, conflicts
   with `frame-ancestors 'none'`/`X-Frame-Options: DENY`
   (`security-headers.mjs:31,43`), and pulls the CDN theme and fonts. It
   violates the self-contained requirement. Dropped.
4. **Vanilla TS View instead of Vue.** It is smaller, but diverges from the
   epic's Vue preference (#634 E21). It is kept as the measured fallback, not
   the default.

## Platform impact

- Migrations: none. Database: untouched. Network: no outbound calls.
- Backward compatibility: flag default off means a byte-identical `/mcp`.
  `/mcp/me` is unchanged regardless of the flag. Text and structured content
  are unchanged when the flag is on.
- Resources: about 200 KiB of extra image bytes. One string is held in memory.
  `resources/read` returns at most the budgeted HTML per call, under the
  existing 60/min rate limit (worst case about 12 MiB/min of egress per
  client IP bucket), which is acceptable. No change to the CPU/memory
  requests in `values.yaml`.
- Build: one extra Vite build step, which adds tens of seconds to the image
  build.
- Risks and mitigations:
  - Host caching by URI serves a stale View after a release. Mitigation: the
    View is tolerant of additive payload fields, and `v1` bumps on breaking
    changes.
  - SDK v1 cannot declare the extension capability. Mitigation: hosts discover
    Apps via tool `_meta` + `resources/list`. Record it and test it in A2.
  - The bundle exceeds the budget. Mitigation: the measured fallback order
    above.
  - Information leakage through the View. Mitigation: the View renders only
    the existing allowlisted projection, and `assertNoLeak` style checks are
    applied to the HTML (no question text or answers; static only).
  - LEGAL naming. Mitigation: the View shows only fields from the
    `structuredContent` contract, and a test forbids certification strings in
    the HTML.
