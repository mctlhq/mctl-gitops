# Tasks: issue-253-q32-the-mcp-serves-an-mcp-app-projects-a

- [ ] 1. Record the 0.1.68 compatibility anchor first. Do this before touching `worker/` or `scripts/mcp-tool-schemas.mjs`. Extend `scripts/record-mcp-fixtures.mjs --current` so it writes three files into `test/fixtures/mcp-<version>/`:
  - `tools-list.json`, as today
  - `catalog.json`, holding `{ text, digest }` from `buildCatalog`
  - `tools-call.json`, an array of `{ name, arguments, response }`. `response` is the exact HTTP body text of the current handler, for the call matrix in design section 4.

  Run it once on the unchanged tree with `package.json` at `0.1.68` and commit `test/fixtures/mcp-0.1.68/` in its own commit. DoD: the three files exist, a re-run reproduces them byte for byte, and `test/mcp-compat.test.ts` passes with the new fixture directory (R22).
- [ ] 2. Add `APP_URI`, `APP_MIME` and `MCP_APPS_SPEC = '2026-01-26'` to `worker/result.mjs` (depends on 1). Leave `ok()`, `typedError()` and `READ_ONLY` unchanged. DoD: the constants are exported, and no other line in the file changes.
- [ ] 3. Write the view sources in `src/mcp-app/` (depends on 2):
  - `view.html`: the skeleton with its meta CSP and placeholders.
  - `view.css`: host variables with light and dark fallbacks, `prefers-color-scheme`, focus ring, nothing wider than 375 px.
  - `view.mjs`: `esc`, `safeHref`, the render functions for overview, list, card, numbers and chrome, `createApp` with the bridge (`ui/initialize`, `ui/notifications/initialized`, `tools/call`, `ui/open-link`, `ui/notifications/size-changed`, and handlers for tool-input, tool-result, host-context-changed, resource-teardown and ping), the parent-only message filter and `boot`.

  DoD: no user-facing literal text in these sources, and every label read from the injected label object. Back is labelled `navWork` inside a `breadcrumbLabel` nav (O1). Source, method and collected-at are unlabelled (O2).
- [ ] 4. Add `buildApp({ root, catalog })` to `scripts/build-mcp-catalog.mjs` (depends on 3). It does five things:
  - builds LABELS from the `ui.ts` keys listed in the design, plus `METRIC_LABELS`, `METRIC_PAGES` and `release`
  - checks that the metric key sets equal the catalog's
  - injects the fallback colours from the site's token source (`resolveMctlCssPath`)
  - inlines CSS, the label JSON (`<` escaped) and JS
  - fails above 40960 bytes

  DoD: `buildApp` is deterministic for the same commit and its output is at most 40960 bytes (R19).
- [ ] 5. Extend `buildProtocol` to `buildProtocol({ appHtml })` (depends on 4):
  - register the resource `portfolio_app` on the SDK server, with `APP_RESOURCE_META` carrying an empty CSP domain list and `prefersBorder`
  - record `initialize`, `tools/list`, `resources/list`, `resources/templates/list` and `resources/read`, plus the two `resources/read` error objects through a new `sdkResponse()` helper
  - write `worker/generated/app.mjs`

  In `scripts/mcp-tool-schemas.mjs`, add `APP_TOOL_META` (`ui.resourceUri` and the flat `ui/resourceUri`) to the four tools. Update the `--current` path of `scripts/record-mcp-fixtures.mjs` to the new signature. DoD: `npm run catalog` writes `catalog.mjs`, `protocol.mjs` and `app.mjs`. `INIT_CAPABILITIES` contains `resources`. `_meta` appears on exactly the four tools (R1, R6).
- [ ] 6. Add the `resources/list`, `resources/templates/list` and `resources/read` cases to `answer()` in `worker/dispatch.mjs` (depends on 5). They are string splices only, with no `getCatalog()` call, and the errors use the codes and messages recorded from the SDK. `worker/tools.mjs` and `worker/index.mjs` stay unchanged. DoD: R2 to R5 and R7 hold, and the dispatcher reads no client capability.
- [ ] 7. Update the existing tests (depends on 6):
  - `test/mcp-parity.test.ts`: the unknown-method case becomes `prompts/list`. Initialize is compared with `capabilities` blanked, plus an explicit assertion that `resources` was added. The overview-only test is replaced by the per-tool value pinning with `PINNED` and `EXEMPT` and their reasons, plus the coverage guard against `TOOL_NAMES` (R25).
  - `test/mcp-fixtures.test.ts`: initialize may differ from 0.1.63 only by version, instructions and the added `capabilities.resources`.
  - `test/support/mcp-cold.mjs` and `test/mcp-cold-start.test.ts`: add `resources/read` (and `resources/list`), bounded by a third of the 0.1.63 cold `get_project` (R21).

  DoD: `npm test` passes.
- [ ] 8. Add the new tests `test/mcp-app-compat.test.ts`, `test/mcp-app-protocol.test.ts`, `test/mcp-app-view.test.ts` and `test/mcp-app-host.test.ts` (see Tests) to the `npm test` list in `package.json` (depends on 7). Regenerate nothing in `package-lock.json`, because no dependency is added. DoD: all four run in `npm test` and pass.
- [ ] 9. Write `src/content/adr/0008-mcp-app-view.md` in EN and RU (depends on 6). It needs the frontmatter `id: 8`, `title {en,ru}`, `seoTitle`, `status: accepted`, `date` and `visibility: public`, and the sections Context, Decision, Consequences, Drivers and Revisit criteria. The decision covers four points: one resource rather than one per tool, spec revision `2026-01-26`, the 40 KiB budget, and second rendering rather than second source. DoD: `test/adr.test.ts` passes (R27).
- [ ] 10. Write this cycle's journal entry `src/content/journal/<date>-q32-the-mcp-serves-an-mcp-app.md` (depends on 9):
  - `issue` #253, `proposal_slug: issue-253-q32-the-mcp-serves-an-mcp-app-projects-a`, `status: in_progress`, `visibility: public`
  - the timestamps as in existing entries, and `interventions: []`
  - `decided` in EN and RU. It states the automated local-host test, says that no host was checked by hand at implementation time, and names real hosts only as not checked.

  DoD: the journal tests pass, and no host is called supported (R28).

## Tests

- [ ] T1. `test/mcp-app-compat.test.ts`:
  - The current `tools/list` with `_meta` removed equals `test/fixtures/mcp-0.1.68/tools-list.json` byte for byte.
  - `_meta` equals `APP_TOOL_META` on exactly the four tools.
  - Every recorded call in `tools-call.json`, replayed against a handler built from `catalog.json`, answers byte for byte the same, both after an `initialize` without `extensions` and after one announcing `io.modelcontextprotocol/ui` (R23, R24).
- [ ] T2. `test/mcp-compat.test.ts` (unchanged code) passes against `mcp-0.1.63`, `mcp-0.1.67` and `mcp-0.1.68` (R22).
- [ ] T3. `test/mcp-app-protocol.test.ts`: the dispatcher's `resources/list`, `resources/templates/list` and `resources/read` match the build-time SDK. That covers the app URI, an unknown URI, a missing or non-string `uri`, a batch, and the protocol-version header. `uri` is `ui://portfolio/app`, `mimeType` is `text/html;profile=mcp-app`, and `_meta.ui.csp` has no domain. `initialize` capabilities contain `resources` (R1 to R5).
- [ ] T4. `test/mcp-parity.test.ts`:
  - `content` and `structuredContent` of `portfolio_overview`, `portfolio_list_projects`, `portfolio_get_project` and `portfolio_metrics` equal the 0.1.63 handler over the full argument matrix.
  - The exemptions are `portfolio_get_architecture`, `portfolio_get_devloop`, `portfolio_get_principles` and `portfolio_get_profile` (not in 0.1.63, pinned against the built pages elsewhere), and the `not_found` error text (code compared only).
  - Pinned plus exempt equals `TOOL_NAMES` (R25).
- [ ] T5. `test/mcp-app-view.test.ts`:
  - The built HTML is at most 40960 bytes, with no `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `sendBeacon`, `import(`, `<script src`, `<link`, `<img`, `@import`, `@font-face` or external `url(`.
  - The skeleton has no text content, and the label values equal `ui[key]` for keys that exist in `src/i18n/ui.ts`.
  - The CSS declares no width above 375px, and the light and dark fallback colours reach 4.5:1 contrast (R13, R14, R18, R19).
- [ ] T6. `test/mcp-app-host.test.ts`, the local fake host driving `createApp` from `src/mcp-app/view.mjs`. Tool results come from the recorded 0.1.68 catalog. It checks:
  - the list (all names and both group labels)
  - opening a card (sends `tools/call portfolio_get_project`, renders highlights, links and `page_url`)
  - back (no new tool call)
  - EN/RU switch (`tools/call` with `lang: 'ru'`, RU text, `aria-pressed`, the root `lang`)
  - numbers (five labels, values, `collected_at`, snapshot caption, page links)
  - dark theme from the host context
  - `ui/open-link` on link activation, and focus moved to the heading
  - escaping of a hostile project name, and messages from a non-parent source ignored (R8 to R12, R15 to R17, R26)
- [ ] T7. `test/mcp-cold-start.test.ts`: cold `resources/read` request CPU median is at most a third of the 0.1.63 cold `get_project` median (R21).
- [ ] T8. The existing `test/mcp-size.test.ts`, `test/mcp-tools.test.ts`, `test/mcp-protocol.test.ts` and `test/mcp-fixtures.test.ts` (updated) pass. `scripts/check-worker-bundle.mjs` in `mcp-worker.yml` stays under 153600 bytes without SDK or zod (R20).
- [ ] T9 (reviewer step, not an acceptance criterion). Load `ui://portfolio/app` in the `mcp-app-debug` harness and in any real host available to the reviewer. Record in the journal's `decided` which hosts were checked and which were not.

## Rollback

The change is additive and ships only in the Worker `portfolio-mcp`. The site image is not affected. If the view or the resource methods misbehave in production, re-run the rollback job of `.github/workflows/mcp-worker.yml` (the `workflow_dispatch` input takes a previous Worker version ID from `wrangler versions list`) to return to the 0.1.68 Worker. No nginx, DNS or gitops change is involved. To remove the feature permanently, revert the merge commit: the `_meta` keys, the resource registration, the dispatcher cases and `src/mcp-app/` go away together. The recorded `test/fixtures/mcp-0.1.68/` stays, because it is still a valid compatibility anchor. Clients lose nothing on rollback: `tools/list` and `tools/call` are the same as 0.1.68 apart from `_meta`.
