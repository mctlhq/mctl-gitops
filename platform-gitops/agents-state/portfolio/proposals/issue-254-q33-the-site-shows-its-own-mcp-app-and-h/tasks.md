# Tasks: issue-254-q33-the-site-shows-its-own-mcp-app-and-h

- [ ] 1. Add `mcpPageTitle`, `mcpPageLede`, `mcpTryHeading`, `mcpTryNote`, `mcpConnectHeading`, `mcpToolsHeading`, `mcpNavLabel`, `mcpRateLimited`, `mcpAppBack` (exact EN/RU strings of R6) and `mcpHosts: { en: [], ru: [] }` (R7) to `src/i18n/ui.ts`. DoD: `test/ui.test.ts` passes, and a new assertion checks each string character for character and that `mcpHosts` has equal length and names in both languages.
- [ ] 2. View fixes in `src/mcp-app/view.mjs`. Focus moves only on renders the person triggered (R33). `renderCard` back label uses `mcpAppBack` (R34). `applyContext` handles a later `locale` (R35). Add `'mcpAppBack'` to `APP_LABEL_KEYS` in `scripts/build-mcp-catalog.mjs`. (depends on 1) DoD: `buildApp` stays under `APP_MAX_BYTES`, and `test/mcp-app-compat.test.ts` and `test/mcp-app-view.test.ts` pass.
- [ ] 3. Add `src/lib/mcp-tools.mjs` with `toolLines(listResult)` and `appTools(listResult)`, and `src/lib/mcp-app-paths.mjs` with `MCP_FRAME_DIST` and `MCP_HOST_DIST`. DoD: both are importable by plain `node --test`.
- [ ] 4. Add the static endpoint `src/pages/mcp-app/frame.html.ts`, returning the `RESOURCE_READ_RESULT` resource text as `text/html; charset=utf-8` (R14). (depends on 2) DoD: after `npm run build`, `dist/mcp-app/frame.html` equals `JSON.parse(RESOURCE_READ_RESULT).contents[0].text` byte for byte.
- [ ] 5. Write `public/mcp-app/host.js`: `createHost` and `boot` per design section 4 (R13, R15 to R24). (depends on 3) DoD: at most 8192 bytes, no imports, and boots only when `document` exists.
- [ ] 6. Add `src/pages/mcp-app/index.astro` per design section 2 (R1, R8 to R13), with the layout CSS in `src/styles/site.css`. (depends on 1, 3, 5) DoD: the page builds, contains no `<iframe>` and no inline script, and has one `<script type="module" src="/mcp-app/host.js">`.
- [ ] 7. Add the footer link `<a href="/mcp-app/"><Lang mcpNavLabel/></a>` to `src/components/Footer.astro` (R2). Add the `llms.txt` Pages line (R4) and update `test/llms-txt.test.ts`. DoD: `test/footer.test.ts` and `test/llms-txt.test.ts` pass, and `Nav.astro` is unchanged.
- [ ] 8. Add `security-headers-mcp-frame.conf` (R26) and `location = /mcp-app/frame.html` in `nginx.conf`, and copy the file in the Dockerfile runtime stage. Leave `security-headers.conf` unchanged (R25). DoD: `nginx -t` passes in the image build.
- [ ] 9. Gates. `scripts/csp-hash.mjs` skips `MCP_FRAME_DIST`. `scripts/check-dist.mjs` allows only `MCP_HOST_DIST` as `.js` (8192-byte cap, referenced only by `mcp-app/index.html`), skips the frame in parity and inline checks, and checks the tool names and `data-tools` against `TOOL_NAMES` and `appTools` (R29, R30, R32). Add the sitemap filter in `astro.config.mjs` (R3). Add the two probes to `scripts/check-headers.mjs` (R28). Update their comments and the ADR-0002 reference. (depends on 3, 4, 6) DoD: `npm run build && node scripts/check-dist.mjs && node scripts/csp-hash.mjs` succeeds and still prints exactly one hash.
- [ ] 10. Write ADR-0009 `src/content/adr/0009-the-site-hosts-its-mcp-app.md`, EN and RU (R38). DoD: `test/adr.test.ts` and `test/title.test.ts` pass.
- [ ] 11. Write this cycle's journal entry (R39). Its `decided` text says which hosts were checked by hand (none unless R7 was amended before approval) and that the R40 checks are reviewer steps. DoD: `test/journal*.test.ts` pass.
- [ ] 12. Add every new test file below to the `test` script in `package.json`. DoD: `npm test` runs them and passes.

## Tests

- [ ] T1. `test/mcp-app-page.test.ts`: covers the source of `src/pages/mcp-app/index.astro`. It uses `Base` with `ui.mcpPageTitle.en` + ` — Dmitrii Mashkov` and `ui.mcpPageLede.en`. It contains the `/work/` fallback link with `ctaWork`, the status region with `mcpRateLimited`, the endpoint `https://dmitriimashkov.com/mcp`, and the external `host.js` module. It contains no `<iframe` and no inline `<script>` body. The title passes `titleProblems`.
- [ ] T2. `test/mcp-tools-page.test.ts`: names from `toolLines(JSON.parse(TOOLS_LIST_RESULT))` equal `TOOL_NAMES` in order. `appTools()` equals the four tools carrying `APP_TOOL_META`. `line` is the first sentence. A synthetic list with an extra tool yields that tool, which shows that no hand-kept list exists.
- [ ] T3. `test/mcp-app-bridge.test.ts` (imports `public/mcp-app/host.js` with fake windows and a fake `fetch`):
  - (a) Messages with the wrong `source`, or an `origin` other than `'null'`, are ignored.
  - (b) A `tools/call` for a non-allowlisted tool, and an unknown method, get `-32601` with no fetch.
  - (c) An allowed call fetches `/mcp` with `credentials: 'omit'` and exactly the three headers, and no `authorization` or `cookie`.
  - (d) A 429 answer calls `onRateLimited` and returns a JSON-RPC error to the frame.
  - (e) A failed first `portfolio_list_projects` with a non-429 status calls `onUnavailable`.
  - (f) `ui/open-link` opens only `https:` URLs.
  - (g) Size is clamped to between 240 and 6000.
  - (h) `ui/initialize` carries the theme and locale of the context.
  - (i) An end-to-end run with the built view (task 2) and the real Worker handler (`createHandler` over the 0.1.68 fixture), wired through the bridge: list, open a project, Back, switch language, open Numbers. Every request reaches the handler with `cf-connecting-ip` set, so it passes through `MCP_RATE_LIMITER`; a limiter stub answering `success: false` yields the rate-limited message.
- [ ] T4. `test/mcp-frame-headers.test.ts`: `security-headers.conf` still contains the current site CSP string and `X-Frame-Options "DENY"`. `security-headers-mcp-frame.conf` holds exactly the eight headers of R26, with the CSP split on `;` compared directive by directive. `nginx.conf` includes the frame file only in `location = /mcp-app/frame.html`, and that location does not include `security-headers.conf`. The Dockerfile copies the frame file.
- [ ] T5. `test/mcp-app-built.test.ts`: takes the `<script type="module">` body out of the `buildApp` HTML, writes it to a temporary `.mjs` file, imports it, and asserts the exports `createApp`, `fromParent`, `boot`, `esc` and `safeHref` (R36).
- [ ] T6. In `test/mcp-app-host.test.ts`, switch the imports to the built script (from T5's helper in `test/support/`). Add cases: (a) the first render after `tool-result` leaves `root.focused` null; (b) a following `act('card')` sets it; (c) the card's back button text is `ui.mcpAppBack.en` / `.ru`; (d) `host-context-changed` with `locale: 'ru'` re-renders in Russian without focus.
- [ ] T7. `test/mcp-frame-endpoint.test.ts`: calls `GET()` of `src/pages/mcp-app/frame.html.ts` and asserts the body equals the `resources/read` text of `worker/generated/protocol.mjs`, with content-type `text/html`.
- [ ] T8. `test/check-dist.test.ts` gains fixture cases: a second `.js` fails; an oversized `host.js` fails; `host.js` referenced from another page fails; frame inline scripts do not count for `csp-hash`; tool names in the page that differ from `TOOL_NAMES` fail.
- [ ] T9. `test/footer.test.ts` and `test/llms-txt.test.ts` cover the new link and line. `test/indexing.test.ts` or `test/seo.test.ts` covers the sitemap filter excluding the frame and host files.
- [ ] Reviewer step, not a test: 375 px and desktop, both themes, keyboard-only walk-through, screenshots attached to the PR, browser check of frame storage isolation and of the unchanged site CSP (R40).

## Rollback

- **Site:** `mctl_rollback_service` to `0.1.69`. That image has no `/mcp-app/` page, no frame location and no `host.js`, and the site CSP is the same in both.
- **Permanent removal:** delete `src/pages/mcp-app/`, `public/mcp-app/host.js`, the footer link, the `llms.txt` line, `security-headers-mcp-frame.conf`, its `nginx.conf` location and Dockerfile line, and the gate allowances, then mark ADR-0009 superseded. `/mcp` and the Worker stay unchanged (ADR-0009 rollback clause).
- **Worker:** only the resource HTML changed (focus, back label, locale). If needed, run the `mcp-worker` workflow with `workflow_dispatch` and the previous version, per `docs/mcp-worker.md`. `tools/call` answers are identical either way.
