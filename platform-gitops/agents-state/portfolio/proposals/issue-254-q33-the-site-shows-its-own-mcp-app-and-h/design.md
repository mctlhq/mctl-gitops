# Design: issue-254-q33-the-site-shows-its-own-mcp-app-and-h

## Current state

- The MCP endpoint is a Cloudflare Worker (`worker/index.mjs`, ADR-0007) on the routes `dmitriimashkov.com/mcp` and `/mcp/`. Its guard order is: host and path, `POST` only, refuse `authorization`/`cookie`, Origin must be absent or `https://dmitriimashkov.com` (`SITE_ORIGIN` in `worker/guards.mjs`), `cf-connecting-ip` required, then `env.MCP_RATE_LIMITER.limit({ key: address })`, which on failure gives `429 {"error":"rate_limited"}`. The limit is 60 per 60 s (`worker/wrangler.json`).
- `scripts/build-mcp-catalog.mjs` runs on `prebuild` (`npm run vendor && npm run catalog && npm test`). The Dockerfile runs `npm run build`, so prebuild runs there too. It writes `public/mcp-catalog.json` and `worker/generated/{catalog,protocol}.mjs` (both gitignored). `buildApp()` inlines `src/mcp-app/view.{html,css,mjs}` plus a label object built from `APP_LABEL_KEYS` of `src/i18n/ui.ts` into one HTML string. `buildProtocol({ appHtml })` records `TOOLS_LIST_RESULT`, `TOOL_NAMES`, `LATEST_PROTOCOL_VERSION`, `APP_URI` and `RESOURCE_READ_RESULT`, whose `contents[0].text` is that HTML. `slim()` strips `/\*[\s\S]*?\*\//g` and `//`-only lines from both the CSS and the JS by regular expression (the #263 P3).
- `src/mcp-app/view.mjs`:
  - `paint()` always calls `root.querySelector('[data-focus]').focus()`, including on the first render that `onToolResult` triggers (the other #263 P3).
  - `renderCard()` labels the breadcrumb back button `L.navWork`, which duplicates the chrome's `navWork` button.
  - `boot()` posts to `win.parent` with `'*'` and accepts only `event.source === win.parent` (`fromParent`).
  - The view's own `<meta>` CSP in `view.html` is `default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; ...`.
  - The rendered markup has no `style=` attributes. Theme variables are set through the CSSOM (`style.setProperty`), which CSP does not govern.
- `test/mcp-app-host.test.ts` drives `createApp` imported from the source `src/mcp-app/view.mjs` against the real Worker handler, and asserts `root.focused === 'h1'` after the first delivered result.
- `security-headers.conf` is included at server level and in every `location` of `nginx.conf`. Its CSP is `default-src 'self'; script-src 'self' __SCRIPT_SRC_HASHES__; style-src 'self'; font-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`, together with `X-Frame-Options DENY` and COOP/CORP `same-origin`. A frame of a site page is therefore refused today. A `srcdoc` or `blob:` frame would inherit this CSP and could not run the view's inline script or style.
- `scripts/csp-hash.mjs` requires exactly one distinct inline script body across `dist/**/*.html`, at most 400 bytes. The Dockerfile seds its output into `security-headers.conf` and greps that no placeholder or unquoted hash remains.
- `scripts/check-dist.mjs` rule (a) fails on any `.js` file under `dist/` (ADR-0002), and rule (b) on unequal `class="l en"` / `class="l ru"` counts per HTML file.
- `scripts/check-headers.mjs` probes `/`, `/healthz`, assets and a 404 path on the built image. CI runs it in `.github/workflows/build.yml` line 86. `scripts/check-links.mjs` resolves internal hrefs against `dist/` (build.yml line 45).
- `astro.config.mjs`: `output: 'static'`, `trailingSlash: 'always'`, and a sitemap `filter` that drops `/404` and `/dev/`. `src/layouts/Base.astro` emits the canonical URL from `Astro.url.pathname`, and `<html>` carries `data-lang` and `data-theme`, which the inline head script sets from the `data-set-lang` / `data-set-theme` clicks.
- `src/components/Footer.astro` has the GitHub, Colophon and release links. `src/components/Nav.astro` has four links. `public/llms.txt` has a `## Pages` list and a `## MCP` section that lists tool names by hand.
- Page titles follow `workPageTitle: 'Work — Dmitrii Mashkov'` (`src/i18n/ui.ts`), and `test/title.test.ts` holds the 65-character budget.
- `.gitignore` is human-only (AGENTS.md), so this cycle cannot add new gitignored output paths. Generated site files therefore come from Astro routes, not from new files under `public/`.

Deployed state checked:
- `mctl_get_service_status(team=labs, service=portfolio)`: Argo CD `labs-portfolio` is Synced and Healthy, image tag `0.1.69`, `base-service`, host `labs-portfolio.mctl.ai`.
- `$MCTL_GITOPS_ROOT/services/labs/portfolio/values.yaml`: image tag `"0.1.69"`, `containerPort: 8080`, ingress hosts `labs-portfolio.mctl.ai` and `dmitriimashkov.com`. So the same nginx image also serves a mirror host where the Worker route `/mcp` does not exist (O3).
- The Worker's live routes and rate limiter could not be observed from this run, because no Cloudflare read tool is available. The design relies on `worker/wrangler.json` and `docs/mcp-worker.md` for them.

## Proposed solution

### 1. Hosting choice: build-time embedding from the same build output

The frame document is an Astro static endpoint, `src/pages/mcp-app/view.html.ts`. Its `GET` returns `JSON.parse(RESOURCE_READ_RESULT).contents[0].text`, imported from `worker/generated/protocol.mjs`, with `content-type: text/html; charset=utf-8`. The output is `dist/mcp-app/view.html`. It is the very string the Worker answers to `resources/read ui://portfolio/app` for the same commit, because both come from one `buildApp()` call in one `npm run catalog`. Two things hold the release identity:
- The view's `appInfo.version` is `labels.release`.
- The existing post-deploy digest check (`docs/mcp-worker.md`) compares the site and the Worker per tag.

Why not read the resource at run time (`resources/read` from `/mcp`, then a `srcdoc` or `blob:` frame)? Such a frame inherits the parent page's CSP. Running the view's inline script and style would then need `'unsafe-inline'` or per-release hashes on the page's own CSP, which weakens or complicates the site policy (issue criterion 4). It would also add a request to the rate limit before the visitor does anything, and need extra frame plumbing. The only gain is that the page shows whatever the Worker serves now, even while the site and the Worker are briefly on different releases. That skew lasts no longer than the existing rollout window, which the post-deploy digest check already bounds. Decision: embed at build time. ADR-0009 records this.

### 2. Page `src/pages/mcp-app/index.astro`

The page uses `Base` with `title={`${ui.mcpPageTitle.en} — Dmitrii Mashkov`}`, which renders `MCP: ask an assistant about this portfolio — Dmitrii Mashkov` (61 characters). This follows the `workPageTitle` pattern without adding a new key: `<title>` is a Latin filing label (AGENTS.md). The description is `ui.mcpPageLede.en`. Structure:

```
<h1><Lang mcpPageTitle/></h1>
<p><Lang mcpPageLede/></p>
<div class="mcp-paths">                       <!-- two columns >= 40rem, stacked below -->
  <section aria-labelledby="mcp-try">
    <h2 id="mcp-try"><Lang mcpTryHeading/></h2>
    <p><Lang mcpTryNote/></p>
    <div id="mcp-app" data-tools='[...allowlist]' data-protocol="<LATEST_PROTOCOL_VERSION>"
         data-title-en="Try it here" data-title-ru="Попробуйте здесь">
      <p class="mcp-app-fallback"><a href="/work/"><Lang navWork/></a></p>
      <p class="mcp-app-status" role="status"></p>   <!-- empty until a 429 -->
    </div>
  </section>
  <section aria-labelledby="mcp-connect">
    <h2 id="mcp-connect"><Lang mcpConnectHeading/></h2>
    <p><code>https://dmitriimashkov.com/mcp</code></p>
  </section>
</div>
<section aria-labelledby="mcp-tools">
  <h2 id="mcp-tools"><Lang mcpToolsHeading/></h2>
  <ul> for each tool: <li><code>{name}</code> <span lang="en">{firstSentence(description)}</span></li> </ul>
</section>
<template id="mcp-rate-limited"><Lang mcpRateLimited/></template>
<script type="module" src="/mcp-app/host.js"></script>
```

Notes on the structure:
- The endpoint URL is not repeated as literal text in the template. It is `SITE + '/mcp'` from a small helper module, `src/lib/mcp-page.ts`. That module also holds the pure functions `toolRows(toolsListResult)`, which returns `{ name, line }[]` in list order with `line` being the first sentence of `description` (`/^.*?\.(?=\s|$)/`), and `appToolAllowlist(toolsListResult)`, which returns the names with `annotations.readOnlyHint === true && _meta.ui.resourceUri === 'ui://portfolio/app'`.
- The tool descriptions are English only (O1). In the page they appear once, outside the `.l` pairs, so `check-dist` rule (b) parity holds, and they carry `lang="en"`.
- Styles go into `src/styles/site.css`, which is vendored to `/styles/`. No inline style is allowed under `style-src 'self'`.
- `Base.astro` needs no change, because a module script in the body is allowed by `script-src 'self'`.

### 3. Host bridge `src/mcp-app/host.mjs`, served as `/mcp-app/host.js`

It is plain JavaScript with no imports, served through the static endpoint `src/pages/mcp-app/host.js.ts`, which returns the source file's text with `content-type: text/javascript`. Its exports are `createHost({ frame, fetchImpl, endpoint, allow, protocolVersion, context, onRateLimited, onUnavailable, openWindow })` → `{ onMessage(event), sendContext(ctx) }`, plus `bootHost(window)`. Behaviour:

- `bootHost`:
  1. Finds `#mcp-app`.
  2. Creates the iframe as in requirement R9, then appends it.
  3. Registers `message` on `window`.
  4. Listens for clicks on `[data-set-lang]` / `[data-set-theme]`. It updates the iframe `title` from `data-title-<lang>`, and forwards `ui/notifications/host-context-changed { theme }` on a theme change.
- `onMessage(event)` drops the event unless all three hold: `event.source === frame.contentWindow`, `event.origin === 'null'`, and `event.data?.jsonrpc === '2.0'`. It handles these messages:
  - `ui/initialize`: replies with `{ protocolVersion: params.protocolVersion, hostInfo: { name: 'dmitriimashkov.com', version: <release> }, hostCapabilities: { openLinks: {}, serverTools: {} }, hostContext: { theme, locale: lang === 'ru' ? 'ru-RU' : 'en-US', displayMode: 'inline', toolInfo: { tool: { name: 'portfolio_list_projects' } } } }`, then hides the fallback.
  - `ui/notifications/initialized`: calls `portfolio_list_projects { lang }`. On success it posts `ui/notifications/tool-input { arguments: { lang } }` and then `ui/notifications/tool-result <result>`.
  - `tools/call`: forwards only if `params.name` is in `allow`, using `params.arguments` as the arguments. Otherwise it replies with error `-32602 tool_not_allowed`.
  - `ui/open-link`: opens the URL only if it is https (same regex as `safeHref`), with `noopener,noreferrer`.
  - `ui/notifications/size-changed`: sets the iframe height to `clamp(height, 240, 4000)` px.
  - `ping`: replies `{}`.
  - Any other request gets `-32601`, and other notifications are ignored.
- Posting to the frame is `frame.contentWindow.postMessage(msg, '*')`. A frame sandboxed without `allow-same-origin` has an opaque origin, so `'*'` is the only target origin that reaches it. The recipient is still pinned by the fixed `contentWindow` reference, and nothing secret is ever sent.
- The call to the endpoint is `fetchImpl(endpoint = '/mcp', { method: 'POST', credentials: 'omit', cache: 'no-store', referrerPolicy: 'no-referrer', headers: { 'content-type': 'application/json', accept: 'application/json, text/event-stream', 'mcp-protocol-version': protocolVersion }, body: JSON.stringify({ jsonrpc: '2.0', id, method: 'tools/call', params: { name, arguments } }) })`. The browser sends `Origin: https://dmitriimashkov.com`, which the Worker allows. The Cloudflare edge sets `cf-connecting-ip`, so the call uses the visitor's own rate-limit bucket (R19).
- An HTTP 429 calls `onRateLimited()`, which copies `#mcp-rate-limited` into the `role="status"` element, and the frame gets error `-32000 rate_limited`. The view's `callTool` returns `null` and keeps or falls back to the list. Any other failure calls `onUnavailable()`, which keeps the fallback link visible, and the frame gets error `-32000 unavailable`.
- Why the iframe gets only `allow-scripts`: no same-origin access means no cookies, no `localStorage`, and no access to the parent DOM. There is no popup, form or top navigation. Links open through `ui/open-link` in the parent (the view already sends this and `preventDefault`s the click). `referrerpolicy="no-referrer"` and `allow=""` complete the boundary.

### 4. Headers for the frame document only

`nginx.conf` gets one new block before `location /`:

```
location = /mcp-app/view.html {
    add_header Cache-Control "no-cache" always;
    include /etc/nginx/security-headers-mcp-frame.conf;
    try_files $uri =404;
}
```

The new `security-headers-mcp-frame.conf` copies the site file's non-CSP headers, with these differences, directive by directive:

| Header / directive | Site (`security-headers.conf`) | Frame document |
| --- | --- | --- |
| `X-Frame-Options` | `DENY` | `SAMEORIGIN` |
| CSP `default-src` | `'self'` | `'none'` |
| CSP `script-src` | `'self' <head-script hash>` | `__MCP_FRAME_SCRIPT_HASHES__` (hashes of the view's inline `<script>` bodies) |
| CSP `style-src` | `'self'` | `__MCP_FRAME_STYLE_HASHES__` (hash of the view's `<style>` body) |
| CSP `font-src` | `'self'` | (absent, falls to `'none'`) |
| CSP `img-src` | `'self' data:` | `data:` |
| CSP `connect-src` | (falls to `'self'`) | `'none'` |
| CSP `frame-ancestors` | `'none'` | `'self'` |
| CSP `base-uri` | `'self'` | `'none'` |
| CSP `form-action` | `'self'` | `'none'` |
| CSP `sandbox` | (absent) | `allow-scripts`, which forces the sandbox even if the document is opened top-level |
| `X-Robots-Tag` | (absent) | `noindex` |

- **Hash computation.** `src/lib/csp.ts` gains `MCP_FRAME_PATH = 'mcp-app/view.html'` and `extractInlineStyles(html)`. `scripts/csp-hash.mjs` skips `MCP_FRAME_PATH` in its default mode and gains a `--frame` mode that prints two lines, the script hash tokens and the style hash tokens of `dist/mcp-app/view.html`. The Dockerfile renders the frame file the same way it renders the site file (`sed`), plus the same grep guards: no placeholder left, no unquoted hash. Then it copies the result to `/etc/nginx/security-headers-mcp-frame.conf`.
- **The page `/mcp-app/` itself keeps the unchanged site set.** The site CSP has no `frame-src` and no `connect-src`, so both fall back to `default-src 'self'`, which allows `/mcp-app/view.html` and `/mcp`. `/mcp-app/host.js` is allowed by `script-src 'self'`. The site CSP is not edited.

### 5. View changes (`src/mcp-app/view.mjs`, `scripts/build-mcp-catalog.mjs`)

- **Focus (#263 P3).**
  - `paint(screen, data, focus)` focuses only when `focus === true`. `show(screen, ctx, { focus = false } = {})` passes it through, as does its own fallback call.
  - `act()` calls `show(..., { focus: true })` for `list`, `numbers`, `card` and `lang`. `onToolResult` calls `show(...)` without focus.
- **Back label.** `renderCard` uses `L.mcpAppBack` for the breadcrumb button. `'mcpAppBack'` is appended to `APP_LABEL_KEYS`.
- **Comment stripping (#263 P3).** `slim()` is split in two:
  - `slimCss`: the block-comment regex is kept, because CSS has no strings that hold `/*`.
  - `slimJs`: trims indentation only and drops lines whose trimmed text starts with `//`, `/**`, `*` or `*/`, which are the doc-comment lines this file uses. The regex across the whole script goes.
  - A new test extracts the `<script type="module">` body from `buildApp()` output, writes it to a temp `.mjs`, and imports it, which fails on a parse error. It then asserts the exports.
  - The view stays under `APP_MAX_BYTES` (40960), which `buildApp` already enforces.
- The resource text changes (new label, focus logic). `tools/call` results are unchanged, so `test/mcp-app-compat.test.ts` and the 0.1.68 fixtures still hold. Any test that pins the resource bytes or the label keys gets the new key.

### 6. Build plumbing and checks

- `astro.config.mjs`: the sitemap `filter` also drops `/mcp-app/view.html` and `/mcp-app/host.js`. Endpoints with an extension should not be listed anyway; the filter makes sure.
- `scripts/check-dist.mjs`:
  - Rule (a) allows exactly `dist/mcp-app/host.js`, if it is at most 8192 bytes and has no `^\s*import\b` line and no `import(`. It may `export` (it is loaded as `<script type="module">`, and the tests import the same exports), but it may not load anything else.
  - A new `checkMcpAppPage()` asserts several things on `dist/mcp-app/index.html`: no `<iframe>`, the fallback `/work/` link, every name of `TOOL_NAMES` in order, and the endpoint `<code>`. It also asserts that `dist/mcp-app/view.html` equals the recorded resource text.
- `scripts/check-headers.mjs` probes `/mcp-app/` (site set, `frame-ancestors 'none'`) and `/mcp-app/view.html` (frame set of R23). It runs `staleHashProblems` against the frame CSP and the served frame body.
- `public/llms.txt`: add `- [MCP](https://dmitriimashkov.com/mcp-app/): try the MCP App here or connect an assistant` under `## Pages`.
- `src/components/Footer.astro`: one link to `/mcp-app/` with the `mcpNavLabel` pair.

### 7. ADR and journal

- `src/content/adr/0009-mcp-app-on-the-site.md` (EN/RU) records:
  - Context: the endpoint is invisible on the site.
  - Decision: build-time embedding (§1), the frame boundary (§3), the scoped headers (§4), and the ADR-0002 exception for exactly one hand-written host script with no framework or bundle, capped at 8 KiB.
  - Consequences: the release skew that the digest check bounds, the mirror host fallback, and that no host is claimed as supported.
  - Drivers and Revisit criteria: a new MCP Apps spec revision, a request for live language following, a real host checked by hand, the host script nearing its cap.
  - Rollback, stated as: delete the page, its footer link, the two endpoints, the nginx location and the frame header file; the Worker, `/mcp` and ADR-0007/0008 are unaffected.
- The journal entry for this cycle is `src/content/journal/2026-12-08-q33-the-site-shows-its-own-mcp-app.md` (the date follows the merge date), `visibility: public`, with interventions as they happen.

## Alternatives

1. **Run-time `resources/read` plus a `srcdoc` frame.** This shows exactly what the Worker serves now. But the frame inherits the page CSP, so `/mcp-app/` would need `'unsafe-inline'` or per-release hashes for script and style. It also spends a rate-limited request on every page view. Dropped (§1).
2. **Render the projects with site components and no frame.** No new security surface, but it is a lookalike, not the versioned `ui://portfolio/app` that issue criterion 2 requires. Dropped.
3. **Serve the frame from a separate origin (for example a Worker subdomain) to get origin isolation without a sandbox.** That needs a new Worker, route or zone change, which AGENTS.md forbids without its own decision. A sandbox without `allow-same-origin` already gives the frame an opaque origin. Dropped.
4. **Answer tool calls locally from `/mcp-catalog.json` instead of calling `/mcp`.** No rate-limit exposure, but it bypasses the endpoint. Issue criterion 10 requires the same per-IP limit as any client, and the page would no longer demonstrate the real endpoint. Dropped.
5. **Bundle the bridge with an Astro `<script>` (hoisted to `/_astro/*.js`).** This hides the ADR-0002 exception behind a hashed file name and runs the bridge through a bundler. A single named, size-capped file is easier to audit and to allow in `check-dist`. Dropped.

## Platform impact

- **Migrations:** none. There is no data and no Worker change. The nginx image gains one location block and one header file, and the Dockerfile gains one render step.
- **Backward compatibility:**
  - `tools/call` answers are unchanged.
  - `resources/read` text changes: the back label becomes `mcpAppBack`, the focus behaviour changes, and the script loses its comments differently. This is additive under the compatibility rule of #250.
  - Every existing page keeps byte-identical headers.
- **Resources:** about 3 to 5 KiB for `host.js`, the view HTML (already below 40 KiB) now also in `dist/`, and one page. Rate limit: one tool call per page view, plus one per click, inside the visitor's own 60-per-minute bucket.
- **Risks and mitigations:**
  - The frame CSP hashes go stale. Mitigations: computed from `dist/` in the Dockerfile, checked by `check-headers` against the served bytes.
  - A message spoofed from another window. Mitigation: the source, origin and shape checks (R14), unit-tested with a foreign `source`, a non-`"null"` origin and malformed data.
  - The frame escapes its boundary. Mitigations: `sandbox="allow-scripts"` on the element and the CSP `sandbox` directive on the document, `connect-src 'none'`, and no `allow-same-origin`.
  - The Worker is not routed on `labs-portfolio.mctl.ai`. Mitigation: the fallback link stays (R21).
  - Version skew between the site and the Worker during rollout. Mitigation: the existing post-deploy digest check, recorded in ADR-0009.
  - The ADR-0002 exception grows. Mitigation: one exact path, an 8 KiB cap, and no imports, enforced by `check-dist`.
