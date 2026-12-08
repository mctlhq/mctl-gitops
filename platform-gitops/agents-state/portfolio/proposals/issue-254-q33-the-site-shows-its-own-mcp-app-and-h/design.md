# Design: issue-254-q33-the-site-shows-its-own-mcp-app-and-h

## Current state

- **Site.** Astro, `output: 'static'`, `trailingSlash: 'always'`, with the sitemap integration and a filter for `/404` and `/dev/` (`astro.config.mjs`). Pages live in `src/pages/` (`index`, `work`, `approach`, `colophon/**`, `404`) and all use `src/layouts/Base.astro`. `Base.astro` writes the canonical link, OG tags and the single inline preference script. That script sets `data-lang` and `data-theme` on `<html>` and handles clicks on `[data-set-lang]` and `[data-set-theme]`. Navigation is in `src/components/Nav.astro` (four links). The footer, `src/components/Footer.astro`, has the GitHub link, the Colophon link and the release. `test/footer.test.ts` pins its existing anchors.
- **No client JS.** ADR-0002 says `dist/` contains no `.js` file and exactly one inline script. `scripts/check-dist.mjs` (a) fails on any `.js` file under `dist/`. `scripts/csp-hash.mjs` scans every `dist/**/*.html` with `INLINE_SCRIPT_RE` (`src/lib/csp.ts`), which excludes only `src=` and `ld+json` scripts. It fails on more than one distinct inline body or a body over 400 bytes.
- **Headers.** `security-headers.conf` is included at server level and in every `location` of `nginx.conf`. Its CSP is `default-src 'self'; script-src 'self' __SCRIPT_SRC_HASHES__; style-src 'self'; font-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`, plus `X-Frame-Options: DENY`, COOP and CORP `same-origin`. The Dockerfile substitutes the hash. `scripts/check-headers.mjs` probes a deployed URL.
- **MCP Worker.** `worker/index.mjs` accepts only host `dmitriimashkov.com`, paths `/mcp` and `/mcp/`, and method `POST`. It rejects `authorization` and `cookie` headers, accepts no `Origin` or only `https://dmitriimashkov.com`, and requires `cf-connecting-ip`. It then applies `env.MCP_RATE_LIMITER.limit({ key: address })`, which answers 429 `{"error":"rate_limited"}`; `worker/wrangler.json` sets 60 requests per 60 seconds. `worker/dispatch.mjs` requires `accept` to include both `application/json` and `text/event-stream` and `content-type: application/json`, and accepts `tools/call` without `initialize`, because it is stateless.
- **MCP App.** `scripts/build-mcp-catalog.mjs` `buildApp` inlines `src/mcp-app/view.{html,css,mjs}` and a label object built from `APP_LABEL_KEYS` of `src/i18n/ui.ts` into one HTML file, capped by `APP_MAX_BYTES` at 40960 bytes. It strips comments with `slim()`, which uses a regex. `buildProtocol` records `resources/read` into `worker/generated/protocol.mjs` as `RESOURCE_READ_RESULT`, alongside `TOOLS_LIST_RESULT`, `TOOL_NAMES` and `APP_URI`. The outputs are gitignored and generated on `prebuild` (`npm run catalog`). `view.html` carries its own meta CSP (`default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; ...`), an inline `application/json` labels script and an inline module script.
- **View behaviour** (`src/mcp-app/view.mjs`). `createApp` speaks MCP Apps 2026-01-26 over `postMessage`. It sends `ui/initialize` and then `ui/notifications/initialized`. It calls tools through the host with `tools/call` and renders a screen on `ui/notifications/tool-result`. `paint()` always runs `root.querySelector('[data-focus]').focus()`, so focus moves even on the first render (#263 P3). `renderCard` labels the back control `L.navWork`, duplicating the chrome's `navWork` button (O1 of #253). `applyContext` handles `theme`, `styles.variables` and `toolInfo`, and ignores a later `locale`. `boot()` posts to `win.parent` with `'*'` and accepts messages only when `event.source === win.parent`.
- **Tests.** `test/mcp-app-host.test.ts` runs the view against a fake host and the real Worker handler, but imports `createApp` from `src/mcp-app/view.mjs`, the source. Nothing checks that the built script parses (#263 P3). `test/llms-txt.test.ts` pins the full text of `public/llms.txt`. `test/title.test.ts` and `titleProblems` (`src/lib/seo.ts`) cap titles at 65 characters.
- **Reserved files.** `.gitignore` is human-only (AGENTS.md), so new build outputs cannot go to a new gitignored `public/` path. The design emits the frame through an Astro endpoint instead.

Deployed state checked:
- `mctl_get_service_status(team=labs, service=portfolio)`: Argo CD `labs-portfolio`, Healthy and Synced, image tag `0.1.69`, host `labs-portfolio.mctl.ai`, port 80, `base-service`.
- `$MCTL_GITOPS_ROOT/services/labs/portfolio/values.yaml`: ingress hosts `labs-portfolio.mctl.ai` and `dmitriimashkov.com`, each with its own TLS secret, and tag `0.1.69`. So the same nginx image answers on both hosts. `/mcp` reaches the Worker only on `dmitriimashkov.com`, where the Worker routes are `dmitriimashkov.com/mcp` and `dmitriimashkov.com/mcp/` per `docs/mcp-worker.md`. On `labs-portfolio.mctl.ai`, `/mcp` falls through to nginx and answers 404. That host is therefore handled by the fallback of R24.
- The Cloudflare Worker's live state (routes, deployed version) was not observed from this run; no Cloudflare tool was available. The statements about it come from `docs/mcp-worker.md` and `worker/wrangler.json`, not from observation.

## Proposed solution

### 1. Hosting choice (issue criterion 2): build-time embedding

The frame document is the exact resource text the Worker serves, emitted by the site's own build:

- `src/pages/mcp-app/frame.html.ts` is a static Astro endpoint. Its `GET()` imports `RESOURCE_READ_RESULT` from `worker/generated/protocol.mjs` and returns `JSON.parse(...).contents[0].text` with `content-type: text/html; charset=utf-8`. Astro writes it to `dist/mcp-app/frame.html`. That string is what `resources/read` of `ui://portfolio/app` answers for the same commit, and the Worker bundle is built from the same `protocol.mjs` by the `mcp-worker` workflow. No `.gitignore` change is needed.
- **Trade-off.** Reading the resource from `/mcp` at run time would always match the live Worker. But the page could then only load it through `srcdoc` or a `blob:` URL, and both inherit the embedding page's CSP. The page would need `script-src 'unsafe-inline'` and `style-src 'unsafe-inline'`, which is exactly the weakening criterion 4 forbids. It would also spend one rate-limited request per page view. Build-time embedding keeps the host page on the unchanged site CSP and gives the frame its own response headers. Its cost is possible version skew for the minutes between the Worker deploy (release workflow) and the site deploy (mctl): the frame may be one release apart from the live tool results. `tools/call` answers are compatibility-pinned (`test/mcp-app-compat.test.ts`), so the view keeps working. **Pick: build-time.**

### 2. The page: `src/pages/mcp-app/index.astro`

- `Base` with `title={`${ui.mcpPageTitle.en} — Dmitrii Mashkov`}` and `description={ui.mcpPageLede.en}`. The canonical URL comes from `Base`.
- The structure is `h1` (`<Lang>` mcpPageTitle), the lede `p`, then `<div class="mcp-paths">` holding two `<section>` elements:
  - `<section id="try" class="mcp-try" data-tools="…" aria-labelledby="try-h">`: `h2` mcpTryHeading, `p` mcpTryNote, `<div data-mcp-slot><a href="/work/"><Lang ctaWork/></a></div>`, and `<p role="status" data-mcp-status hidden><Lang mcpRateLimited/></p>`.
  - `<section id="connect" aria-labelledby="connect-h">`: `h2` mcpConnectHeading, `<p><code>https://dmitriimashkov.com/mcp</code></p>`, then for each `ui.mcpHosts` entry an `h3` name and an `ol` of steps, as an EN/RU pair.
- Then `<section id="tools">` with `h2` mcpToolsHeading and a `ul` of `<li><code>{name}</code> <span lang="en">{line}</span></li>` from `toolLines()`.
- `<script is:inline type="module" src="/mcp-app/host.js"></script>`. The `src=` attribute keeps it outside `INLINE_SCRIPT_RE`, and `is:inline` stops Astro from bundling it.
- Layout CSS goes into `src/styles/site.css`, which `scripts/vendor-assets.mjs` vendors as `site.<hash>.css`. `.mcp-paths` is a grid with one column, and two columns at `min-width: 60rem`. `.mcp-try iframe` has `width: 100%; border: 1px solid var(--line); min-height: 240px; display: block`. There are no inline styles.

### 3. `src/lib/mcp-tools.mjs` (catalogue parity)

- `toolLines(listResult)` returns `[{ name, line, app }]` in `tools/list` order. `line` is the description up to and including the first `. `, or the whole description. `app` is true when `_meta?.ui?.resourceUri === APP_URI`.
- `appTools(listResult)` returns the names with `app === true`.
- The page imports `TOOLS_LIST_RESULT` and `APP_URI` from `worker/generated/protocol.mjs` (with `// @ts-ignore`, like the tests) and passes `JSON.parse(TOOLS_LIST_RESULT)`. The tool list and `data-tools` are thus derived from the same recorded `tools/list` the Worker serves. Adding a tool in `scripts/mcp-tool-schemas.mjs` updates the page with no page edit.

### 4. The host bridge: `public/mcp-app/host.js`

Plain ES module, no dependencies, at most 8192 bytes. It is committed as source and copied to `dist/mcp-app/host.js`. It exports pure functions for Node tests and boots only when `document` exists.

- `createHost({ frameWindow, post, fetchImpl, tools, context, onRateLimited, onUnavailable, openWindow })` returns `{ onMessage(event) }`.
  - **Validation:** `event.source === frameWindow && event.origin === 'null'`, `data.jsonrpc === '2.0'`. Anything else is ignored (R18).
  - **`ui/initialize`** answers `{ protocolVersion: '2026-01-26', hostInfo: { name: 'dmitriimashkov.com', version }, hostCapabilities: { openLinks: {} }, hostContext: { theme, locale, toolInfo: { tool: { name: 'portfolio_list_projects' } } } }`.
  - **`ui/notifications/initialized`** triggers the first `portfolio_list_projects` call, then posts `tool-input` and `tool-result` (R15). If that call fails without a 429 it calls `onUnavailable()` (R24).
  - **`tools/call`:** `tools.includes(params.name)`, otherwise `-32601` and no fetch (R17). Allowed calls go through `fetchImpl('/mcp', …)` with exactly the init of R16. On 429 it calls `onRateLimited()` and answers `{ error: { code: -32000, message: 'rate_limited' } }`. On another non-200 status, or invalid JSON, it answers `-32000` `unavailable`. On 200 it answers `{ result: body.result }` or `{ error: body.error }`.
  - **`ui/open-link`:** `^https:\/\/[^\s"'<>]+$` (the same rule as the view's `safeHref`), then `openWindow(url)` (R20).
  - **`ui/notifications/size-changed`:** clamped height (R21). **`ping`:** `{}`. Every other method with an id gets `-32601`.
  - Messages go out through `post(msg)`, which is `frameWindow.postMessage(msg, '*')` (R19).
- `boot(document, window)` reads `section[data-tools]`. It creates the iframe with the attributes of R13 and swaps it into `[data-mcp-slot]`, keeping the link node for R24. It adds a `message` listener on `window` and a `MutationObserver` on `<html>` attributes `data-theme` and `data-lang`, which drives R22. `onRateLimited` un-hides `[data-mcp-status]`.
- No credentials: the page site sets no cookies (ADR-0004), `fetch` uses `credentials: 'omit'`, and the frame has an opaque origin (no `allow-same-origin`). The frame therefore has no `localStorage`, `sessionStorage`, IndexedDB or cookies of its own, and no access to the parent's. The CSP `sandbox allow-scripts` directive on the frame response keeps it sandboxed even when it is opened directly.

### 5. Frame response headers (issue criterion 4)

- New file `security-headers-mcp-frame.conf` holds the eight headers of R26. In `nginx.conf`, a new `location = /mcp-app/frame.html { include /etc/nginx/security-headers-mcp-frame.conf; try_files $uri =404; }` is placed before `location /`. Exact-match locations win in nginx, and a location-level `add_header` replaces the inherited set, so the site headers do not leak in.
- The Dockerfile gains `COPY security-headers-mcp-frame.conf /etc/nginx/security-headers-mcp-frame.conf` in the runtime stage. `nginx -t` already runs there.
- Directive by directive for the frame:
  - `default-src 'none'`: nothing loads by default.
  - `script-src 'unsafe-inline'` and `style-src 'unsafe-inline'`: the view is a single inline file. This is the same policy as its own meta CSP and is confined to an opaque-origin sandbox.
  - `img-src data:`: the same as the meta CSP.
  - `connect-src 'none'`: the frame makes no network request; all data goes through the host.
  - `base-uri 'none'` and `form-action 'none'`.
  - `frame-ancestors 'self'`: only the site may embed it, and `X-Frame-Options: SAMEORIGIN` does the same for older browsers.
  - `sandbox allow-scripts`.
- Nothing about the site CSP changes. For `/mcp-app/` itself, `frame-src` and `connect-src` fall back to `default-src 'self'`, which already allows the same-origin frame and `/mcp`.

### 6. Gate changes

- `src/lib/mcp-app-paths.mjs` exports `MCP_FRAME_DIST = 'mcp-app/frame.html'` and `MCP_HOST_DIST = 'mcp-app/host.js'`.
- `scripts/csp-hash.mjs` skips `MCP_FRAME_DIST`. `scripts/check-dist.mjs` allows exactly `MCP_HOST_DIST` as `.js`, at most 8192 bytes and referenced only from `mcp-app/index.html`. It skips the frame in the parity and inline checks, and it checks the tool names and `data-tools` of R32.
- `astro.config.mjs`: the sitemap filter also drops `/mcp-app/frame.html` and `/mcp-app/host.js`.
- `scripts/check-headers.mjs` adds the two probes of R28.

### 7. View changes (`src/mcp-app/view.mjs`)

- `paint(screen, data, { focus = false } = {})` calls `.focus()` only when `focus` is set. `show(screen, ctx, opts)` passes it on. `act()` calls `show(..., { focus: true })` for `list`, `numbers`, `card` and `lang`. `onToolResult` and the fallback `show('list')` inside a failed `show` keep the `focus` value of the call that caused them. A first render from `tool-result` therefore never moves focus (R33).
- `renderCard` uses `L.mcpAppBack` for the back button (R34). `APP_LABEL_KEYS` gains `'mcpAppBack'`.
- `applyContext`: when `ctx.locale` is a string starting `ru` or `en`, it differs from `state.lang`, and `state.screen` is set, it calls `setLang` and `show(state.screen, state.ctx)` without focus (R35). `start()` keeps its existing locale handling.
- `buildApp` output stays under 40960 bytes. `tools/call` is untouched.

### 8. Records

- **ADR-0009** "The site hosts its own MCP App", EN and RU. **Context:** issue #254, ADR-0002, ADR-0007, ADR-0008. **Decision:** build-time embedding with the trade-off of section 1; the frame boundary (sandbox, origin and source check, allowlist, no credentials, scoped headers); one external module on one page as a narrowing of ADR-0002. **Consequences:** version skew, rate limit shared with every client, no App on `labs-portfolio.mctl.ai`. **Rollback:** delete the page, the footer link, `host.js`, the frame endpoint and the frame location and header file; `/mcp` and the Worker are unaffected. **Drivers;** **Revisit criteria:** a host-supplied sandbox proxy pattern in the MCP Apps spec, CSP changes, Worker moving off `/mcp`.
- **Journal entry** `src/content/journal/2026-12-DD-q33-the-site-shows-its-own-mcp-app.md`, with `interventions: []` unless one occurs.

## Alternatives

1. **Read the resource from `/mcp` at run time and inject it with `srcdoc` or a `blob:` URL.** Always in step with the live Worker. Dropped: both inherit the parent's CSP, so the page CSP would need `'unsafe-inline'`, and every page view would cost a rate-limited request. It also turns a no-JS-safe static page into a page whose App depends on one more network round trip.
2. **Rebuild the view from site components (Astro and CSS-toggle cards).** No JavaScript at all. Dropped: criterion 2 forbids a lookalike, and it would not exercise the real resource.
3. **Serve the frame from a separate origin (for example a subdomain) instead of an opaque-origin sandbox.** That is the "sandbox proxy" pattern some MCP Apps hosts use. Dropped: it needs a DNS and route change outside this repository's deploy rules (AGENTS.md: DNS only through Cloudflare MCP, a new zone change needs its own decision). `sandbox="allow-scripts"` without `allow-same-origin` already gives an opaque origin with no storage or cookie access.
4. **Inline the host bridge into the page.** Dropped: it would be a second inline script, breaking the one-inline-script, 400-byte rule and `csp-hash.mjs`, and it would need a second hash in the site-wide CSP.

## Platform impact

- **Migrations:** none. No data store, no Worker change, no gitops values change. The new image ships through the usual release and `mctl` deploy path. The Worker is redeployed by the release workflow because its resource HTML changes (focus fix, back label, locale handling).
- **Backward compatibility:** `tools/call` answers are byte for byte unchanged (`test/mcp-app-compat.test.ts`). `resources/read` text changes, and that is allowed for a versioned resource. Every existing page keeps its headers and CSP.
- **Resources:** about 8 KiB of JS on one page, the frame file of about 16 KiB, and one more nginx location. On the Worker, page visitors add `tools/call` traffic under the existing per-IP limit. The Workers Free budget is the same as for any client; each screen change is one request, and the view caches results.
- **Risks and mitigations:**
  - *A weakened CSP slips into the site header.* Mitigation: R27 tests pin `security-headers.conf` and the frame header file, and `check-headers.mjs` probes both at run time.
  - *The frame header set is not applied, so the site's `X-Frame-Options: DENY` blocks the frame.* Mitigation: an exact-match location, the R28 probe, and the R40 reviewer check.
  - *A message from another window drives the bridge.* Mitigation: the `source` and `origin` checks of R18, and only allowlisted read-only tools are forwarded.
  - *`host.js` grows into a bundle.* Mitigation: the 8192-byte cap and single-file allowance in `check-dist.mjs`.
  - *On `labs-portfolio.mctl.ai`, `/mcp` is 404.* Mitigation: the fallback of R24.
  - *Frame and Worker at different releases.* Mitigation: compatibility-pinned tool results (O4).
