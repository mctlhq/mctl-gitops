# Tasks: issue-254-q33-the-site-shows-its-own-mcp-app-and-h

- [ ] 1. Add the nine keys `mcpPageTitle`, `mcpPageLede`, `mcpTryHeading`, `mcpTryNote`, `mcpConnectHeading`, `mcpToolsHeading`, `mcpNavLabel`, `mcpRateLimited` and `mcpAppBack` to `src/i18n/ui.ts`, with the EN and RU text exactly as in the table in requirements.md. DoD: `test/ui.test.ts` passes, and every value matches the table character for character.
- [ ] 2. View fixes in `src/mcp-app/view.mjs` (depends on 1).
  - `paint()` and `show()` take a `focus` flag. `act()` passes `true`. `onToolResult` and the internal fallback pass `false`.
  - `renderCard()` labels the breadcrumb back button `L.mcpAppBack`.
  - Append `'mcpAppBack'` to `APP_LABEL_KEYS` in `scripts/build-mcp-catalog.mjs`.
  - DoD: the first render leaves focus alone, a triggered render focuses the `[data-focus]` heading, and the card shows Back / Назад.
- [ ] 3. Split `slim()` in `scripts/build-mcp-catalog.mjs` into `slimCss` (keeps the block-comment regex) and `slimJs` (indentation plus whole comment lines only: `//`, `/**`, `*`, `*/`). DoD: `buildApp()` still enforces `APP_MAX_BYTES`, and the module script from the built HTML imports cleanly (T2).
- [ ] 4. Add `src/lib/mcp-page.ts` with `MCP_ENDPOINT = 'https://dmitriimashkov.com/mcp'`, `toolRows(toolsListResult)` and `appToolAllowlist(toolsListResult)`, as in design §2. DoD: pure functions with no Astro imports, covered by T3.
- [ ] 5. Add `src/mcp-app/host.mjs` (no imports) with `createHost` and `bootHost`, as in design §3: the source, origin and shape checks, the method table, the allowlist, `fetch` with `credentials: 'omit'`, 429 → `onRateLimited`, other failures → `onUnavailable`, https-only `ui/open-link`, clamped `size-changed`, `title` update and theme forwarding (depends on 4). DoD: T4 to T7 pass, and the file is at most 8192 bytes.
- [ ] 6. Add the static endpoints (depends on 5).
  - `src/pages/mcp-app/view.html.ts` returns `JSON.parse(RESOURCE_READ_RESULT).contents[0].text` from `worker/generated/protocol.mjs` as `text/html; charset=utf-8`.
  - `src/pages/mcp-app/host.js.ts` returns the text of `src/mcp-app/host.mjs` as `text/javascript`.
  - DoD: `dist/mcp-app/view.html` and `dist/mcp-app/host.js` exist after `npm run build`.
- [ ] 7. Add the page `src/pages/mcp-app/index.astro`, with the markup of design §2, and its styles in `src/styles/site.css`: `.mcp-paths` is two columns at `min-width: 40rem` and one column below, and the iframe is `width: 100%` with a border (depends on 1, 4, 6). DoD:
  - The title is `MCP: ask an assistant about this portfolio — Dmitrii Mashkov`, and the description is the EN `mcpPageLede`.
  - The canonical URL is `https://dmitriimashkov.com/mcp-app/`.
  - The static HTML has no `<iframe>`, and the `/work/` fallback link is present.
  - The tool list is rendered from `toolRows()`.
- [ ] 8. Add one footer link `<a href="/mcp-app/">` with the `mcpNavLabel` pair to `src/components/Footer.astro`, and update `test/footer.test.ts` to expect it. `Nav.astro` is unchanged. DoD: `footer.test` and `nav.test` pass.
- [ ] 9. Sitemap and llms.txt.
  - Extend the `astro.config.mjs` sitemap `filter` to drop `/mcp-app/view.html` and `/mcp-app/host.js`.
  - Add the `## Pages` line `- [MCP](https://dmitriimashkov.com/mcp-app/): try the MCP App here or connect an assistant` to `public/llms.txt`, and update `test/llms-txt.test.ts` if it pins the list.
  - DoD: `dist/sitemap-0.xml` lists `/mcp-app/` and neither endpoint.
- [ ] 10. CSP helpers and dist checks (depends on 6).
  - `src/lib/csp.ts` gains `MCP_FRAME_PATH` and `extractInlineStyles`.
  - `scripts/csp-hash.mjs` skips `MCP_FRAME_PATH` by default and gains a `--frame` mode that prints the script hashes, then the style hashes.
  - `scripts/check-dist.mjs` gets the narrowed rule (a) for `dist/mcp-app/host.js` (8 KiB, no import) and the new `checkMcpAppPage()` of design §6.
  - DoD: `node scripts/check-dist.mjs` and `node scripts/csp-hash.mjs` pass on a fresh build, and any other `.js` under `dist/` still fails.
- [ ] 11. Frame headers (depends on 10).
  - Add `security-headers-mcp-frame.conf` with the placeholders `__MCP_FRAME_SCRIPT_HASHES__` and `__MCP_FRAME_STYLE_HASHES__`, with exactly the header set in the design §4 table.
  - Add `location = /mcp-app/view.html` to `nginx.conf`.
  - Add a Dockerfile step that renders and guards the frame file the way it does `security-headers.conf`, and copies it to `/etc/nginx/security-headers-mcp-frame.conf`.
  - `security-headers.conf` is not edited.
  - DoD: `nginx -t` passes in the image, and `test/nginx.test.ts` covers the new block.
- [ ] 12. Extend `scripts/check-headers.mjs` with the `/mcp-app/` and `/mcp-app/view.html` probes of design §6, and extend `test/check-headers.test.ts` (depends on 11). DoD: the CI `check-headers` step passes against the built image.
- [ ] 13. Write the ADR `src/content/adr/0009-mcp-app-on-the-site.md` in EN and RU, in the existing ADR form: Context, Decision, Consequences, Drivers, Revisit criteria, with `visibility: public`. It covers the items listed in design §7, including the explicit rollback sentence. DoD: `test/adr.test.ts` and `test/title.test.ts` pass, and the check-dist parity of `l en`/`l ru` holds.
- [ ] 14. Write this cycle's journal entry `src/content/journal/<merge-date>-q33-the-site-shows-its-own-mcp-app.md` per AGENTS.md, with `visibility: public`. It states that no assistant host was checked by hand and claims none. DoD: the journal tests pass.
- [ ] 15. Register every new test file in the `test` script of `package.json`. DoD: `npm test` runs them.

## Tests

- [ ] T1. `test/mcp-app-host.test.ts` (existing, updated): after `deliver()` (the first render), `root.focused` stays `null`. After `act('card')`, `act('list')`, `act('numbers')` and `act('lang')`, it is `'h1'`. The card's breadcrumb button text is `labels.en.mcpAppBack`, or `labels.ru.mcpAppBack` in RU. The test drives the view module extracted from the built HTML (T2 helper), not `src/mcp-app/view.mjs`.
- [ ] T2. `test/mcp-app-built-script.test.ts`: take the `<script type="module">` body out of `buildApp()` output, write it to a temp `.mjs`, and `import()` it. The import must not throw (it parses). It must export the functions `createApp`, `fromParent`, `boot`, `esc` and `safeHref`.
- [ ] T3. `test/mcp-page-tools.test.ts`:
  - `toolRows(JSON.parse(TOOLS_LIST_RESULT))` has the same names, in the same order, as `TOOL_NAMES`. Each line is the first sentence of the recorded description.
  - The tool list in `src/pages/mcp-app/index.astro` is produced by `toolRows` and has no hand-typed tool name.
  - The test fails if a tool is added to the recorded list but not rendered.
  - `appToolAllowlist` returns exactly `portfolio_overview`, `portfolio_list_projects`, `portfolio_get_project` and `portfolio_metrics` for the current recording.
- [ ] T4. `test/mcp-page-host.test.ts` (security boundary), using fake `frame` and `fetchImpl`. It drops messages:
  - with a foreign `source`,
  - with `origin` other than `"null"`,
  - with non-JSON-RPC data.

  It also covers:
  - `tools/call` for `portfolio_get_profile` or an unknown name gets an error, and `fetchImpl` is not called.
  - `resources/read` and an unknown method get `-32601`.
  - Every fetch uses `credentials: 'omit'`, `POST` to `/mcp`, and no `authorization` or `cookie` header.
  - The host context holds only `theme`, `locale`, `displayMode` and `toolInfo`.
  - `ui/open-link` opens only https URLs, with `noopener,noreferrer`.
- [ ] T5. `test/mcp-page-host.test.ts` (end to end): the built view (T2 module) and the host are wired together over fake `postMessage`, with `fetchImpl` backed by the real `createHandler` over the 0.1.68 fixture with `origin: https://dmitriimashkov.com`. After `initialized` the list renders. Then the test opens a project, goes back, opens the numbers and switches to RU. No model is involved, and every call goes through `fetchImpl`.
- [ ] T6. Rate limit: with a handler whose `MCP_RATE_LIMITER.limit` returns `{ success: false }`, the endpoint answers 429. The host calls `onRateLimited` once, the frame gets a JSON-RPC error, and the page's status element contains the `mcpRateLimited` EN/RU pair (source check of the `<template>`). A 404 or a network error calls `onUnavailable` instead.
- [ ] T7. Frame resource identity: the body `src/pages/mcp-app/view.html.ts` returns equals `JSON.parse(RESOURCE_READ_RESULT).contents[0].text` of a fresh `buildProtocol({ appHtml: buildApp(...).html })`. `checkMcpAppPage()` asserts the same on `dist/`.
- [ ] T8. `test/nginx.test.ts` and `test/csp.test.ts`:
  - `security-headers.conf` is byte-identical to its pre-change content.
  - The `location = /mcp-app/view.html` block includes only `security-headers-mcp-frame.conf`.
  - The frame file's CSP has exactly the directives of the design §4 table, and `X-Frame-Options SAMEORIGIN`.
  - `extractInlineStyles` and `csp-hash --frame` produce quoted tokens that match the view's bodies.
  - `csp-hash` default mode ignores `MCP_FRAME_PATH`.
- [ ] T9. `test/check-dist.test.ts`: `dist/mcp-app/host.js` under 8 KiB with no import passes. Any other `.js`, a `host.js` over 8 KiB, or a `host.js` with an `import` fails. `checkMcpAppPage()` fails on an `<iframe>` in the static HTML, a missing `/work/` link or a missing tool name.
- [ ] T10. `test/seo.test.ts`, `test/title.test.ts` and `test/indexing.test.ts`: `/mcp-app/` has a canonical URL, its title and description are as in R1, it is in the sitemap, and `/mcp-app/view.html` and `/mcp-app/host.js` are not.
- [ ] T11. CI: `scripts/check-links.mjs` resolves every internal link of `dist/mcp-app/index.html` and of the footer. `scripts/check-headers.mjs` passes against the built image with the new probes.

Reviewer steps (not tests or acceptance criteria):
- Check 375 px width and keyboard-only use, and attach screenshots of both themes to the pull request.
- Look for CSP violations in a browser console on `/mcp-app/` and inside the frame.

## Rollback

- **The page misbehaves after a release.** Roll the site back to the previous tag with `mctl_rollback_service` (team `labs`, service `portfolio`, target `0.1.69` or the previous tag). The Worker is untouched by this cycle, so `/mcp` keeps serving.
- **Permanent removal in a follow-up pull request.** Delete:
  - `src/pages/mcp-app/` (page and both endpoints),
  - the footer link,
  - `src/mcp-app/host.mjs` and `src/lib/mcp-page.ts`,
  - the `nginx.conf` location, `security-headers-mcp-frame.conf` and its Dockerfile step,
  - the `check-dist` and `csp-hash` exceptions,
  - the `llms.txt` line,

  and mark ADR-0009 superseded. The endpoint, its tools and `ui://portfolio/app` stay unchanged. The view changes of tasks 2 and 3 (focus, Back label, comment stripping) are independent and can stay.
