# Design: issue-253-q32-the-mcp-serves-an-mcp-app-projects-a

## Current state

The public MCP endpoint is the Cloudflare Worker `portfolio-mcp` (`worker/wrangler.json`, ADR-0007 `src/content/adr/0007-public-mcp-on-a-worker.md`). Its request path:

- `worker/index.mjs` `createHandler({ catalogJson, contentDigest })` runs the guards (host and path, method, credentials, Origin, `cf-connecting-ip`, rate limiter, bounded read, JSON parse; `worker/guards.mjs`) and then calls `dispatch()`.
- `worker/dispatch.mjs` is a JSON-RPC dispatcher without the SDK (issue #237). `answer()` handles `initialize`, `tools/list`, `tools/call` and `ping`. Everything else is `-32601 Method not found`. `initialize` splices `INIT_CAPABILITIES`, and `tools/list` returns the string `TOOLS_LIST_RESULT`. Both come from `worker/generated/protocol.mjs`.
- `worker/tools.mjs` holds `TOOLS` (eight tools: `validate` plus `run`), `DESCRIPTIONS`, `INSTRUCTIONS` and `SERVER_NAME`. `worker/result.mjs` holds `ok()`, `typedError()` and `READ_ONLY`.
- `scripts/build-mcp-catalog.mjs`:
  - `buildCatalog({ root })` reads `src/content/projects/*.{en,ru}.md`, `src/data/metrics.json`, `src/data/platform.json`, `src/i18n/ui.ts` (imported directly through Node type stripping) and `package.json`. It returns the canonical catalog `text` and its SHA-256 `digest`.
  - `buildProtocol()` registers the zod schemas from `scripts/mcp-tool-schemas.mjs` (`registerToolDefinitions`) on a real `McpServer` (SDK 1.32.2). It records `initialize` and `tools/list` through `WebStandardStreamableHTTPServerTransport` (`sdkResult()`).
  - The CLI writes `public/mcp-catalog.json`, `worker/generated/catalog.mjs` and `worker/generated/protocol.mjs`. All three are gitignored (`.gitignore`: `/worker/generated/`).
- No resource is registered today, so the recorded capabilities are `{"tools":{"listChanged":true}}` (`test/fixtures/mcp-0.1.63/initialize.json`). The four tools' registrations carry no `_meta`.
- Tests:
  - `test/mcp-compat.test.ts` with `test/support/mcp-compat.ts` (`compatProblems`) checks the current `tools/list` against every `test/fixtures/mcp-*/tools-list.json`. Today those are `mcp-0.1.63` and `mcp-0.1.67`. There is no `mcp-0.1.68` fixture yet.
  - `test/mcp-parity.test.ts` compares the dispatcher with the frozen SDK handler in `test/support/mcp-baseline-0.1.63/`. Its `cases` include `{ name: 'unknown method', body: resources/list }`, which this change turns into a real answer. Its initialize cases compare whole bodies with only `instructions` blanked, so the added `resources` capability breaks them too. It has a dedicated "portfolio_overview results are unchanged" test (overview only), and the generic loop string-compares the other 0.1.63 tools' non-error bodies (see Open question O3 in requirements).
  - `test/mcp-fixtures.test.ts` asserts that `initialize` equals the 0.1.63 fixture apart from `serverInfo.version` and `instructions`.
  - `test/mcp-cold-start.test.ts` with `test/support/mcp-cold.mjs` measures cold CPU for `initialize`, `tools/list` and `get_project`. It asserts that new CPU is at most a third of the 0.1.63 handler's.
  - `test/mcp-size.test.ts` keeps each tool result at or under 64 KiB.
  - `scripts/check-worker-bundle.mjs` (run in `.github/workflows/mcp-worker.yml` after `wrangler deploy --dry-run`) caps the bundle at 153600 bytes and rejects `node_modules/@modelcontextprotocol/` and `node_modules/zod/`. ADR-0007 records the bundle at 39.19 KiB after #237.
- `scripts/record-mcp-fixtures.mjs --current` writes `test/fixtures/mcp-<package.json version>/tools-list.json` from `buildProtocol()`. `package.json` is at `0.1.68`.
- `npm test` (run in `prebuild`) lists every test file explicitly. A new test file has to be added to that list.
- UI strings available in `src/i18n/ui.ts`: `navWork`, `navLabel`, `breadcrumbLabel`, `workGroupPlatform`, `workGroupProducts`, `workPrivateRepo`, `detailsNumbersSummary`, `statRepositories`, `statCommits`, `statReleases`, `statServices`, `statDevloopProposals`, `statCaptionPrefix`, `statAttribution`, `langEn`, `langRu`, `langSwitchToEn`, `langSwitchToRu`. There is no generic "Back" label and no "Source"/"Method"/"Collected" label.
- The site renders numbers through `src/components/Stat.astro` and `formatStat()` / `snapshotDate()` in `src/lib/metrics.ts` (null renders as an em dash; the snapshot date is `generated_at.slice(0, 10)`). Repositories, commits, releases and services appear on `/`, and DevLoop proposals on `/approach/` (Numbers details block). Neither block has an element id.
- Journal entries (`src/content/journal/*.md`) are frontmatter-only (`journalSchema` in `src/content.config.ts` is strict), so the host-check list goes into `decided.en` / `decided.ru`. ADRs follow `src/content/adr/0007-*.md`: frontmatter `id`, `title {en,ru}`, `seoTitle`, `status`, `date`, `visibility`, and bilingual sections Context, Decision, Consequences, Drivers, Revisit criteria, checked by `test/adr.test.ts`.

Deployed state checked:
- `mctl_get_service_status(team=labs, service=portfolio)`: Argo CD `labs-portfolio` Synced and Healthy, image tag `0.1.68`, host `labs-portfolio.mctl.ai`, `base-service`, no database. This is the nginx site image, which this cycle does not change.
- `$MCTL_GITOPS_ROOT/services/labs/portfolio/values.yaml`: `image.tag: "0.1.68"`, consistent with the call above.
- The Worker `portfolio-mcp` is deployed to Cloudflare by `.github/workflows/mcp-worker.yml`. No tool available to this run can read Cloudflare, so the deployed Worker version and its current bundle size were not observed. The 39.19 KiB figure is ADR-0007's record from #237, not a current measurement. Gap recorded as O5.
- Prior org work: `gh pr view 1180 -R mctlhq/mctl-api` shows an embedded MCP App `ui://mctl-stats/view.html` with `text/html;profile=mcp-app`, empty CSP `connectDomains` / `resourceDomains`, and refresh through `tools/call`. `gh issue view 404 -R mctlhq/.github` pins SEP-1865 at `ext-apps/specification/2026-01-26/apps.mdx` and the nested `_meta.ui.visibility` semantics (default `["model","app"]`). `gh issue view 421 -R mctlhq/.github` describes `mcp-app-debug` 0.9.0 (Playwright, Chromium) and is still in research. That is why this design uses an equivalent local host rather than adding that package.

## Proposed solution

### Specification pinned

MCP Apps, SEP-1865, specification revision `2026-01-26` (`modelcontextprotocol/ext-apps`, `specification/2026-01-26/apps.mdx`):
- UI resource URI scheme `ui://`, MIME type `text/html;profile=mcp-app`.
- Tool linkage `_meta.ui.resourceUri`, plus the deprecated flat `_meta["ui/resourceUri"]` for older hosts.
- Resource `_meta.ui.csp` (`connectDomains`, `resourceDomains`).
- View-to-host JSON-RPC over `postMessage`: `ui/initialize`, `ui/notifications/initialized`, `tools/call`, `ui/open-link`, `ui/notifications/size-changed`.
- Host-to-view: `ui/notifications/tool-input`, `ui/notifications/tool-result`, `ui/notifications/host-context-changed`, `ui/resource-teardown`, `ping`.
- Client support is announced as `capabilities.extensions["io.modelcontextprotocol/ui"]`.

The constant `MCP_APPS_SPEC = '2026-01-26'` lives in `worker/result.mjs`, next to `APP_URI = 'ui://portfolio/app'` and `APP_MIME = 'text/html;profile=mcp-app'`. Build, Worker and tests import it from there.

### 1. View source: `src/mcp-app/`

- `src/mcp-app/view.html` is the skeleton. It contains `<!doctype html>`, `<meta charset>`, `<meta name="viewport" content="width=device-width">`, and a `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'">`. It holds placeholders for the CSS, the label JSON and the script, and an empty `<main id="app">`. No visible text.
- `src/mcp-app/view.css` contains:
  - Colours through the host's standard style variables (`var(--color-background-primary, <fallback>)`, `--color-text-primary`, `--color-text-secondary`, `--color-border-primary`, `--font-sans`, `--font-mono`).
  - Light and dark fallbacks under `:root[data-theme=light]`, `:root[data-theme=dark]` and `@media (prefers-color-scheme: dark)` for `:root:not([data-theme])`. Fallback values are the site's surface colours, so contrast holds.
  - `system-ui` font fallback, no `@font-face`. `max-width: 100%`, `overflow-wrap: anywhere` on text, flex-wrap on button rows, and no width above 375 px.
  - `:focus-visible` outline, and buttons at least 24 px tall (the `test/a11y.test.ts` floor).
- `src/mcp-app/view.mjs` is plain JS, no dependencies. It is inlined into `<script type="module">`. Its parts:
  - `esc(s)`: HTML escaping for every interpolated string. `safeHref(u)` accepts only `https://` URLs; anything else renders as text without a link.
  - Pure render functions over `(state, labels)` that return HTML strings: `renderOverview`, `renderList`, `renderCard`, `renderNumbers`, and `renderChrome` (a `nav` with `aria-label=labels.navLabel` holding the Work and Numbers buttons, and the EN/RU group with `aria-pressed` and `aria-label` set to `langSwitchToEn` / `langSwitchToRu`).
  - Screens:
    - Overview: from `portfolio_overview`, the `name` heading, `role`, `thesis`, and a link to `site_url`.
    - List: grouped under `workGroupPlatform` / `workGroupProducts` by `group`, in result order. Each project is a `<button>` with its `name` that opens the card, followed by `summary`, `stack`, and a link to `page_url` whose text is the `page_url` host and path.
    - Card: a breadcrumb `nav` (`aria-label=breadcrumbLabel`) whose button is labelled `navWork` and returns to the list (open question O1). Then the `name` heading linked to `page_url`, `summary`, `stack`, `highlights` list, `links` (label to url), `repo_url` link if present, and `workPrivateRepo` when `private`.
    - Numbers: heading `detailsNumbersSummary`. One row per metric: the label from `METRIC_LABELS[key]`, the value via the same rule as `formatStat` (null renders as an em dash), the `source` identifier, `method` verbatim, `<time datetime=collected_at>` (O2), and a link to `METRIC_PAGES[key]`. Then the caption `${statCaptionPrefix} ${snapshot_generated_at.slice(0,10)}` (the same rule as `snapshotDate`) and `statAttribution`.
  - `createApp({ root, post, labels })` returns `{ onMessage }`. It holds state `{ lang, screen, cache: Map<toolName+args, structuredContent>, pending: Map<id, resolve> }`.
  - Bridge requests carry incrementing ids: `ui/initialize` with `{ protocolVersion: MCP_APPS_SPEC, appInfo: { name: 'portfolio', version: release }, appCapabilities: {} }`, `tools/call`, `ui/open-link`. Notifications: `ui/notifications/initialized` and `ui/notifications/size-changed` (from a `ResizeObserver` on `document.documentElement` when available).
  - Incoming messages: `ui/notifications/tool-input` stores `arguments.lang` as the initial language. `ui/notifications/tool-result` picks the screen from `hostContext.toolInfo.tool.name` when the host sent it, else from the result shape: `projects` means list, `highlights` means card, `metrics` means numbers, `pages` means overview. An `isError` result renders the list through a `tools/call` of `portfolio_list_projects`, with no error prose. `ui/notifications/host-context-changed` applies `theme` and `styles.variables` (only the spec's documented `--color-*` / `--font-*` names, through `style.setProperty`). `ui/resource-teardown` replies `{}`. `ping` replies `{}`.
  - Initial language: the tool input `lang`, else `en` if `hostContext.locale` does not start with `ru`, else `ru`.
  - Language switch: set `lang`, set `document.documentElement.lang`, and re-call the current screen's tool with `{ ...args, lang }`. Numbers re-render from the cached result, because `portfolio_metrics` takes no `lang`.
  - Links: a click on `a[data-open]` calls `preventDefault()` and sends `ui/open-link {url}`. If the host answers with an error, the view falls back to `window.open(url, '_blank', 'noopener')`. The anchor keeps a real `href`, `target=_blank` and `rel=noopener`.
  - After each screen render, focus moves to the screen's `h1`/`h2` (`tabindex="-1"`).
  - The view accepts messages only where `event.source === window.parent`. The boot (`if (typeof window !== 'undefined') boot(window)`) reads labels from the inline `<script type="application/json" id="labels">`.

### 2. Generator: `scripts/build-mcp-catalog.mjs`

- New `buildApp({ root, catalog })`:
  - Reads `src/mcp-app/view.{html,css,mjs}` and builds `LABELS`. LABELS contains `{ en, ru }` maps of the ui.ts keys listed above, `METRIC_LABELS` (`repos` to `statRepositories`, `commits` to `statCommits`, `releases` to `statReleases`, `services` to `statServices`, `devloop_proposals` to `statDevloopProposals`), `METRIC_PAGES` (`${SITE}/` for the first four and `${SITE}/approach/` for `devloop_proposals`) and `release`.
  - The `METRIC_LABELS` and `METRIC_PAGES` key sets must equal `catalog.metrics.items[].key`, or the build fails.
  - Inlines CSS, label JSON (with `<` escaped as `\u003c`) and script. Collapses indentation and comment lines with a small regex pass, and no minifier dependency.
  - Fails the build if the HTML is over 40960 bytes. Returns `{ html }`.
- Fallback colours for `view.css` are injected from the same token source the site uses: `resolveMctlCssPath()` in `scripts/check-contrast.mjs`, light and dark `--mctl-surface-*-bg` / `-fg` / `-fg-muted` / `-line`. They are not retyped, so they cannot drift.
- `APP_RESOURCE_META = { ui: { csp: { connectDomains: [], resourceDomains: [] }, prefersBorder: true } }`.
- `buildProtocol({ appHtml })` now also calls `server.registerResource('portfolio_app', APP_URI, { mimeType: APP_MIME, _meta: APP_RESOURCE_META }, () => ({ contents: [{ uri: APP_URI, mimeType: APP_MIME, text: appHtml, _meta: APP_RESOURCE_META }] }))`. The resource gets no `title` or `description`, so there is no new prose. `buildProtocol` records with `sdkResult()`:
  - `initialize`, whose capabilities now include `resources`
  - `tools/list`
  - `resources/list`
  - `resources/templates/list`
  - `resources/read` for `APP_URI`
  - the error objects of `resources/read` for an unknown URI and for missing `uri`. A new helper `sdkResponse()` keeps the error, where `sdkResult()` fails on it.
- It writes `worker/generated/app.mjs` with `RESOURCES_LIST_RESULT`, `RESOURCE_TEMPLATES_LIST_RESULT` and `RESOURCE_READ_RESULT` as pre-serialised strings, and `RESOURCE_READ_ERRORS = { unknown: {code,message}, invalid: {code,message} }`. `protocol.mjs` keeps its exports, and `INIT_CAPABILITIES` now includes `resources`.
- `scripts/mcp-tool-schemas.mjs`: `APP_TOOL_META = { ui: { resourceUri: APP_URI }, 'ui/resourceUri': APP_URI }`, passed as `_meta` in the `registerTool` config of `portfolio_overview`, `portfolio_list_projects`, `portfolio_get_project` and `portfolio_metrics`. The SDK emits `_meta` as the last key of each tool, so removing it gives back the 0.1.68 bytes (R23).

### 3. Worker: `worker/dispatch.mjs`, `worker/result.mjs`

- `worker/result.mjs` adds `APP_URI`, `APP_MIME` and `MCP_APPS_SPEC`. `ok()` and `typedError()` are unchanged (R7).
- `worker/dispatch.mjs` imports from `./generated/app.mjs` and adds three cases to `answer()`:
  - `resources/list`: `success(id, RESOURCES_LIST_RESULT)`
  - `resources/templates/list`: `success(id, RESOURCE_TEMPLATES_LIST_RESULT)`
  - `resources/read`: if `params?.uri` is not a string, `failure(id, RESOURCE_READ_ERRORS.invalid.code, ...message)`. If it is `APP_URI`, `success(id, RESOURCE_READ_RESULT)`. Otherwise `failure(id, RESOURCE_READ_ERRORS.unknown.code, ...)`.
- These are string splices, with no JSON parse and no catalog parse (`getCatalog` is not called), so the cold cost is one string copy of about 41 KiB. `worker/tools.mjs` is unchanged: the tool `run` functions and `TOOLS` stay as they are. The dispatcher stays stateless and does not read the client's `extensions`, so every client gets the same answers (R24).
- `INSTRUCTIONS` is not changed: this cycle adds no prose.

### 4. Fixtures and compatibility tests

- Task 1, before any other change:
  - Extend `scripts/record-mcp-fixtures.mjs --current` to also write `catalog.json` (`{ text, digest }` from `buildCatalog`) and `tools-call.json`. `tools-call.json` is an array of `{ name, arguments, response }`, where `response` is the exact HTTP body text from `createHandler({ catalogJson, contentDigest })` for every tool over the compat call matrix: both languages, all groups, every slug, metrics, the four platform tools, one `not_found` slug and one invalid `lang`.
  - Run it on the unchanged tree to create `test/fixtures/mcp-0.1.68/`.
  - Recording against a frozen catalog keeps the comparison byte-exact across weekly `metrics.json` refreshes.
- New `test/mcp-app-compat.test.ts`:
  - R23: parse the current `TOOLS_LIST_RESULT`, delete `_meta` from each tool, `JSON.stringify`, and require string equality with the fixture text. Assert `_meta` deep-equals `APP_TOOL_META` on exactly the four tools.
  - R24: build a handler from the fixture catalog, send `initialize` once without `extensions` and once with `extensions: {"io.modelcontextprotocol/ui": {"mimeTypes": ["text/html;profile=mcp-app"]}}`, replay every recorded call, and require byte equality with `response` in both runs.
  - Future cycles that change a description must re-record the next release's fixture. That is the existing ADR-0007 practice.
- `test/mcp-compat.test.ts` needs no code change. It picks up `mcp-0.1.68` automatically, because it scans `test/fixtures/mcp-*`.
- `test/mcp-parity.test.ts`:
  - The `unknown method` case becomes `prompts/list`, still `-32601` on both sides.
  - Initialize cases compare with `capabilities` blanked, plus an assertion that the new capabilities equal the baseline's plus the `resources` member.
  - New test "0.1.63 tool results are pinned by value", which replaces the overview-only test. `PINNED = ['portfolio_overview', 'portfolio_list_projects', 'portfolio_get_project', 'portfolio_metrics']`. For each pinned tool, over the full argument matrix (no args, `{}`, both langs, both groups, every slug in `EXPECTED_SLUGS`), it asserts `deepEqual` of `result.content` and `result.structuredContent` and string equality of `content[0].text` against the 0.1.63 handler.
  - `EXEMPT` with reasons:
    - `portfolio_get_architecture`, `portfolio_get_devloop`, `portfolio_get_principles`: added after 0.1.63, so no frozen handler exists. Values are pinned against the built `/approach/` page by `test/mcp-platform-tools.test.ts` and `test/mcp-platform-data.test.ts`.
    - `portfolio_get_profile`: added in #250 (0.1.68), no 0.1.63 handler. Values are pinned against the built home page by `test/mcp-profile.test.ts` and `test/home-profile.test.ts`.
    - The `not_found` result of `portfolio_get_project`: its text gained `message` and `slug` in #250. This is a documented error-text change allowed by ADR-0007, so only `isError` and `error.code` are compared.
  - A guard test asserts `PINNED ∪ keys(EXEMPT)` equals `TOOL_NAMES` from `worker/generated/protocol.mjs`.
- `test/mcp-fixtures.test.ts`: initialize equals the 0.1.63 fixture apart from `serverInfo.version`, `instructions` and the added `capabilities.resources`. That third difference is asserted explicitly.
- New `test/mcp-app-protocol.test.ts`: dispatcher versus the build-time SDK (`buildProtocol` with the built HTML) for `resources/list`, `resources/templates/list`, `resources/read` (app URI, unknown URI, missing `uri`, non-string `uri`), inside a batch, and with the `mcp-protocol-version` header. Also: `mimeType === APP_MIME`, `_meta.ui.csp` has no non-empty domain list, and `uri === APP_URI`.

### 5. View tests

- `test/mcp-app-view.test.ts` (static checks of the built HTML from `buildApp`):
  - `Buffer.byteLength(html) <= 40960`.
  - No banned network constructs (R13 list, regex over the HTML), no `http:`/`https:` origin in `src`/`href` attributes of the template, no `<script src`, `<link`, `<img`, `@import`, `@font-face`.
  - Every user-facing string: the view sources `src/mcp-app/view.html` and `view.mjs` contain no text node or string literal with a letter outside markup, attribute names, CSS and code identifiers. Tested by stripping tags and scripts from `view.html` and asserting an empty text, and by asserting the label JSON keys are a subset of `Object.keys(ui)` with values equal to `ui[key]`.
  - CSS declares no `width`/`min-width` above 375px.
  - Light and dark fallback pairs meet 4.5:1, using the same WCAG luminance formula as `scripts/check-contrast.mjs`.
- `test/mcp-app-host.test.ts` (R26, the equivalent local host). It imports `src/mcp-app/view.mjs` and drives `createApp` with a fake `root` (an object with `innerHTML`, a `querySelector` stub and focus tracking) and a fake host that records posted messages and answers `ui/initialize` with `hostContext {theme:'dark', locale:'en-US', toolInfo}`. Tool calls are answered from fixture results produced by the real handler over the recorded 0.1.68 catalog. Checks:
  - the list renders every project name and both group labels
  - opening a slug sends `tools/call portfolio_get_project {slug, lang:'en'}` and the card renders its highlights, links and `page_url`
  - back renders the list with no new `tools/call`
  - RU sends `tools/call` with `lang:'ru'`, renders the RU names and labels, and sets `aria-pressed`
  - numbers render all five metric labels, values, `collected_at` and the snapshot caption
  - `theme` `dark` sets `data-theme`
  - link clicks send `ui/open-link`
  - an HTML-bearing project name is escaped
  - messages from a non-parent source are ignored
  - The `mcp-app-debug` harness itself is a reviewer step, not a CI dependency (see the journal).

### 6. Cold start and bundle

- `test/support/mcp-cold.mjs` gains the bodies `resources/read` (`{uri:'ui://portfolio/app'}`) and `resources/list`. In `test/mcp-cold-start.test.ts`, `resources/read` is measured against the 0.1.63 `get_project` cold cost as reference, with the same factor 3 bound, because 0.1.63 had no resource. Import time stays a diagnostic.
- Bundle: today's bundle (about 39 KiB after #237 plus four tools) grows by the HTML string, about 41 KiB. The JSON-in-JS escaping adds `\"` and `\n`. The 153600-byte check in `mcp-worker.yml` still applies, and `scripts/check-worker-bundle.mjs` is unchanged. A new unit test computes the size of `worker/generated/*.mjs` plus `worker/*.mjs` as an early warning (below 140 KiB) without needing wrangler.

### 7. ADR and journal

- `src/content/adr/0008-mcp-app-view.md` (EN and RU, the Nygard sections of `test/adr.test.ts`):
  - Context: hosts that render MCP Apps, and #250's additive rule.
  - Decision:
    - One resource `ui://portfolio/app` shared by four tools. One view routes between screens itself, so screen changes need no host remount, one CSP and one size budget apply, and one HTML string is in the bundle instead of four.
    - Specification revision `2026-01-26`.
    - Size budget 40 KiB uncompressed, within the 150 KiB bundle.
    - The view is a second rendering of the catalog, not a second source.
    - No network, and an empty CSP domain list.
    - The stateless server does not vary answers by client capability.
  - Consequences: bundle growth, and the 0.1.68 fixture as the compatibility anchor.
  - Drivers.
  - Revisit criteria: a new spec revision, the bundle nearing 150 KiB, the site embedding the view (next issue), or app-only tools becoming necessary.
- `src/content/journal/<date>-q32-the-mcp-serves-an-mcp-app.md`, with `status: in_progress` and the five timestamps filled as existing entries do. Its `decided` (EN and RU) states:
  - The automated local-host test ran.
  - Checked by hand: none at implementation time. The implementer cannot run a real host.
  - Not checked by hand: every real host, for example Claude, ChatGPT, VS Code and Goose. They are named only as unchecked, never as supported.
  - The reviewer or owner updates the list in the closing commit after a manual check with `mcp-app-debug` or a real host.

## Alternatives

1. One UI resource per tool (`ui://portfolio/list`, `/project`, `/numbers`, `/overview`). Dropped: four HTML files share the same CSS, bridge and labels, which would quadruple bundle growth toward the 150 KiB cap. Moving between list and card inside the view would also mean crossing resources the host must remount. The specification allows many tools to share one resource.
2. Serve the view from the static site (nginx) and point `_meta` to it, or have the view fetch `/mcp-catalog.json`. Dropped: the specification requires the HTML to come from `resources/read`. A fetch violates AC 3 and needs a non-empty `connectDomains`. Serving from the site is the next issue and is out of scope.
3. Use `@modelcontextprotocol/ext-apps` (App class) or a UI framework in the view, and `mcp-app-debug` with Playwright in `npm test`. Dropped: an `App` bundle and a framework do not fit 40 KiB comfortably and add dependencies to the artefact. The bridge needed here is about 8 JSON-RPC messages. Playwright and Chromium inside the Docker `prebuild` `npm test` would change the image build, which is out of scope, and `.github#421` has not finished vetting `mcp-app-debug`. The local fake host tests the same protocol messages, and the real harness stays a documented reviewer step.
4. Vary `tools/list` by client capability (omit `_meta` for non-Apps clients). Dropped: the endpoint is stateless. `tools/list` arrives in a separate HTTP request with no memory of `initialize`, so it cannot know the client's capabilities, and the issue explicitly allows the additive `_meta`.

## Platform impact

- Migrations: none. No data store and no change to nginx, the image, the site CSP or the Worker routes. The site image keeps building as before. The view is not added to `public/`.
- Backward compatibility:
  - `tools/list` gains only `_meta` on four tools (R23, fixture-proven).
  - `tools/call` is byte-identical (R24).
  - `initialize` gains `capabilities.resources`, which a compliant client ignores if it does not use resources.
  - `resources/list`, `resources/read` and `resources/templates/list` change from `-32601` to real answers. That is additive.
  - `test/mcp-compat.test.ts` passes against 0.1.63, 0.1.67 and 0.1.68.
- Resource impact:
  - Worker bundle grows by about 41 KiB, staying well under 150 KiB.
  - Module parse grows by one string literal.
  - `resources/read` CPU is a string splice, guarded by the cold-start test.
  - The `resources/read` response is about 42 KiB. It is not a tool result, so the 64 KiB check of `test/mcp-size.test.ts` does not apply, but the 40 KiB HTML cap keeps it below that anyway.
  - It counts against the same rate limiter (60 per minute per address).
- Risks and mitigations:
  - Hosts differ in MCP Apps support. Mitigation: no host is claimed as supported without a hand check (journal), the view tolerates a missing `toolInfo`, `theme` or `locale`, and falls back on result-shape detection and `prefers-color-scheme`.
  - A host might inject its own script and be blocked by the meta CSP. Mitigation: the meta CSP allows inline scripts and blocks only network. If a hand check shows a host failing because of it, the meta tag can be dropped, because the resource `_meta.ui.csp` already restricts the network.
  - A spec revision changes. Mitigation: the revision is pinned in one constant and in the ADR's revisit criteria.
  - XSS through content. Mitigation: `esc()` on every interpolation, `https://`-only hrefs, and a test with a hostile name.
  - Fixture drift (descriptions edited later). Mitigation: R23 is bound to the 0.1.68 fixture, and later cycles record their own release fixture as ADR-0007 already requires.
- Deployment: through the existing release-triggered `mcp-worker.yml` (AGENTS.md exception for `portfolio-mcp`). Nothing is deployed by hand.
