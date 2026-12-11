# The MCP serves an MCP App: projects and numbers as an interactive view (Q32)

## Context

The public MCP endpoint `https://dmitriimashkov.com/mcp` (Cloudflare Worker `portfolio-mcp`, ADR-0007) returns JSON tool results only. A host that supports MCP Apps (MCP Apps extension, SEP-1865, specification revision `2026-01-26`, extension id `io.modelcontextprotocol/ui`) can show a tool result as an interactive HTML view inside a sandboxed iframe. This cycle adds one such view, `ui://portfolio/app`, which shows the project list, one project card and the numbers with their source and collection time. The person moves between them, and switches between EN and RU, inside the view through the host bridge. None of this needs another model turn.

The change has to be additive. #250 (release 0.1.68) replaced the 0.1.63 byte freeze with the compatibility rule of ADR-0007. A client that does not use MCP Apps must get the same `tools/list` and `tools/call` answers as before, apart from the additive `_meta` field on four tools. The Worker must stay inside the Workers Free CPU budget and the 150 KiB bundle check. The view must not become a second source of data: every text in it comes from `src/i18n/ui.ts`, the project files and `src/data/metrics.json`, through `scripts/build-mcp-catalog.mjs`. The cycle also restores explicit value-level pinning of the 0.1.63 tool results (P3 from the review of #260).

## User stories

- AS a person using an MCP host with MCP Apps support I WANT to see the portfolio's projects, one project card and the numbers as an interactive view SO THAT I can browse them without asking the model again for each step.
- AS a person reading in Russian I WANT to switch the view to RU and back SO THAT I read the same content the site shows in my language.
- AS an MCP client without MCP Apps support I WANT the same `tools/list` and `tools/call` answers as release 0.1.68, apart from the additive `_meta` SO THAT nothing I rely on breaks.
- AS the site owner I WANT the view built from the same sources as the site and checked by tests SO THAT the view cannot drift from the site or leak requests to third parties.

## Acceptance criteria (EARS)

Protocol and resource (issue AC 1, 2)
- R1. WHEN a client sends `initialize`, THE SYSTEM SHALL answer with `capabilities` that contain `resources` in addition to `tools`, exactly as the MCP SDK 1.32.2 recorded at build time declares them. All other fields stay as they are today.
- R2. WHEN a client sends `resources/list`, THE SYSTEM SHALL answer with exactly one resource. Its `uri` is `ui://portfolio/app`, its `mimeType` is `text/html;profile=mcp-app` (the MIME type named by the MCP Apps specification revision `2026-01-26`) and its `_meta.ui.csp` declares no domains.
- R3. WHEN a client sends `resources/read` with `uri` `ui://portfolio/app`, THE SYSTEM SHALL answer with one `contents` entry carrying that `uri`, that `mimeType`, the built view HTML as `text`, and the same `_meta.ui` as in `resources/list`.
- R4. IF `resources/read` names any other `uri`, or has no string `uri`, THEN THE SYSTEM SHALL answer with the same JSON-RPC error code the MCP SDK 1.32.2 answers for that request. A test compares the two at build time.
- R5. WHEN a client sends `resources/templates/list`, THE SYSTEM SHALL answer what the SDK answers for a server with one static resource (`{"resourceTemplates":[]}`).
- R6. THE SYSTEM SHALL declare `_meta.ui.resourceUri` = `ui://portfolio/app` on `portfolio_overview`, `portfolio_list_projects`, `portfolio_get_project` and `portfolio_metrics` in `tools/list`. It SHALL also declare the deprecated flat key `_meta["ui/resourceUri"]`, which the same specification revision still names for older hosts. The other four tools SHALL have no `_meta`.
- R7. WHILE any tool is called, THE SYSTEM SHALL return the same `content` and `structuredContent` as before this change, and SHALL add no `_meta` to tool results.

View behaviour (issue AC 3, 4, 5, 6)
- R8. WHEN the host delivers a tool result through `ui/notifications/tool-result`, THE view SHALL render the screen for that result: the overview for `portfolio_overview`, the list for `portfolio_list_projects`, the card for `portfolio_get_project` and the numbers for `portfolio_metrics`.
- R9. WHEN the person opens a project from the list, THE view SHALL call `portfolio_get_project` through the host bridge (`tools/call`) and render the card. No model turn is involved.
- R10. WHEN the person activates the back control on a card, THE view SHALL render the list again without a new tool call, unless the language has changed since the list was fetched.
- R11. WHEN the person switches between EN and RU, THE view SHALL fetch the current screen's data again in the chosen language through `tools/call` (`lang` argument) and render it. Labels SHALL change in the same render, and the root `lang` attribute SHALL follow.
- R12. WHEN the person opens the numbers, THE view SHALL call `portfolio_metrics` through `tools/call` unless it already holds that result, and render every metric with its label, value, `source`, `method` and `collected_at`, and the snapshot date.
- R13. THE view SHALL make no network request of its own: it SHALL NOT contain `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `navigator.sendBeacon`, dynamic `import(`, an external `<script src>`, `<link>`, `<img>`, `@import`, `@font-face` or `url(` pointing outside the document.
- R14. THE view SHALL take every string it renders either from a tool result or from a label object that the generator builds from `src/i18n/ui.ts`. The view's source SHALL contain no user-facing literal text.
- R15. THE view SHALL link each project to its `page_url` and each number to the page on the site that shows it (`https://dmitriimashkov.com/` for repositories, commits, releases and services, `https://dmitriimashkov.com/approach/` for DevLoop proposals). It SHALL open links through `ui/open-link`, with the anchor's own `href` as the fallback.
- R16. WHEN the host context carries `theme` `light` or `dark`, at initialization or in `ui/notifications/host-context-changed`, THE view SHALL apply that theme. IF the host gives no theme, THEN THE view SHALL follow `prefers-color-scheme`.
- R17. THE view SHALL be operable with the keyboard alone: native `<button>` and `<a>` elements in DOM order, a visible focus indicator, `aria-pressed` on the language buttons, and focus moved to the new screen's heading after each screen change.
- R18. THE view SHALL fit a 375 px wide container without horizontal scrolling: no fixed width above 375 px, long strings wrap, and `max-width: 100%` applies to its blocks.

Build, size and performance (issue AC 7, 8)
- R19. THE build SHALL produce the view as one HTML file with inline CSS and inline JS, at most 40960 bytes uncompressed, from sources in `src/mcp-app/`, through `scripts/build-mcp-catalog.mjs`. The output goes into the gitignored `worker/generated/`.
- R20. THE Worker bundle SHALL stay within the existing `scripts/check-worker-bundle.mjs` limit of 153600 bytes and SHALL contain no MCP SDK, zod or UI framework.
- R21. WHEN `resources/read` is measured on a cold isolate in `test/mcp-cold-start.test.ts`, THE request CPU median SHALL be at most a third of the 0.1.63 handler's cold `get_project` median, the same bound the existing requests meet.

Compatibility and pinning (issue AC 9, 13, 14)
- R22. BEFORE any change to `worker/` or `scripts/mcp-tool-schemas.mjs`, THE cycle SHALL record `test/fixtures/mcp-0.1.68/tools-list.json` from the unchanged tree. It SHALL also record `test/fixtures/mcp-0.1.68/catalog.json` and `test/fixtures/mcp-0.1.68/tools-call.json` (exact response texts of a fixed call set), and `test/mcp-compat.test.ts` SHALL pass against all recorded fixtures.
- R23. WHEN the current `tools/list` has `_meta` removed from every tool, THE SYSTEM SHALL equal `test/fixtures/mcp-0.1.68/tools-list.json` byte for byte.
- R24. WHEN a client that did not announce `io.modelcontextprotocol/ui` in `initialize` calls any recorded tool against the recorded 0.1.68 catalog, THE SYSTEM SHALL answer byte for byte as `tools-call.json` records. A client that did announce it SHALL get the same bytes.
- R25. THE test suite SHALL compare `content` and `structuredContent` of every call of `portfolio_overview`, `portfolio_list_projects`, `portfolio_get_project` and `portfolio_metrics` with the frozen 0.1.63 handler (`test/support/mcp-baseline-0.1.63/`). It SHALL fail if a tool name is neither pinned nor listed as exempt with a reason.

Tests and records (issue AC 10, 11, 12)
- R26. A test SHALL load the built view in a local host (a fake host that speaks the MCP Apps postMessage protocol), feed it recorded tool results, and check the list, the project card, the language switch and the numbers, including the `tools/call` requests the view sends.
- R27. A new ADR `src/content/adr/0008-mcp-app-view.md` (EN and RU, Nygard form with Drivers and Revisit criteria) SHALL record why one resource rather than one per tool, the pinned specification revision `2026-01-26`, the 40 KiB size budget, and that the view is a second rendering of the site's data, not a second source.
- R28. This cycle's journal entry SHALL state, in `decided` (EN and RU), which hosts were checked by hand and which were not, and SHALL name no host as supported without a check.

## Out of scope

- Write tools, forms, sign-in, any personal data.
- Contact and profile content of #250 beyond what `portfolio_get_profile` already returns. The view does not render the profile, architecture, DevLoop or principles tools.
- A2UI, OpenAI Apps SDK specific extensions (`openai/*` `_meta` keys), submission to a connector directory.
- Showing the view on the site itself (next issue).
- Changes to nginx, the image, the site's CSP, `src/pages/`, or the Worker's routes.
- App-only tools (`_meta.ui.visibility: ["app"]`). The view calls only the existing model-visible tools.
- Adding the `mcp-app-debug` npm package, Playwright or Chromium to the dependency tree.

## Open questions

- O1 (copy, owner decides). The site has no generic "Back" label. The proposal uses the destination's existing label `navWork` ("Work" / "Работы") as the back control, inside a breadcrumb `nav` labelled `breadcrumbLabel`. If the owner wants a generic back label instead, proposed copy: EN `Back`, RU `Назад`. The implementer does not add it unless the owner approves it.
- O2 (copy, owner decides). The site renders no labels for a metric's source, method and collection time. The proposal shows them unlabelled: the source identifier (`github`, `mctl`), the `method` string verbatim from `metrics.json` (English only, as the data is), and `collected_at` in a `<time>` element as `YYYY-MM-DD HH:MM UTC`. If the owner wants labels, proposed copy: EN `Source` / `Method` / `Collected`, RU `Источник` / `Метод` / `Собрано`. A `stale: true` flag likewise has no site label and is not rendered; proposed copy if wanted: EN `stale`, RU `устарело`.
- O3. The issue says that since #260 only `portfolio_overview` results are compared with 0.1.63. In the current tree, the loop in `test/mcp-parity.test.ts` ("the dispatcher answers like the 0.1.63 handler") still string-compares every non-error `tools/call` body of the four 0.1.63 tools, and only the dedicated per-tool test covers overview alone. R25 adds the explicit per-tool comparison anyway, so pinning no longer depends on the transport loop's exemption list.
- O4. The home page's stats section and the approach page's Numbers block have no element id, so number links point at the page, not a fragment. Adding ids touches `src/pages/`, which is outside the issue's file list.
- O5. The deployed Worker (Cloudflare) could not be observed from this run. Only the nginx image deployment was checked (see design).
