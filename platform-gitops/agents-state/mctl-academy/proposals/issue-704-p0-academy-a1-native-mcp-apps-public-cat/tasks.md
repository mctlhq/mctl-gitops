# Tasks: issue-704-p0-academy-a1-native-mcp-apps-public-cat

One bounded implementation PR, default off behind `ACADEMY_MCP_APPS`, against
main at or after `b52500b15219a04affd188068d96b7eefc46e7fb`. No deploy, no
gitops change, no auth or scope change, no live host probe, no new runtime
dependency. M0 #683 and #672 are independent and untouched. The progress card
(`server/academy/progress-widget.*`) and `/mcp/me` are not changed.

- [ ] 1. Add `server/academy/academy-app.html`: a hand-written,
  self-contained App modelled on `server/academy/progress-widget.html`, with
  the bridge, a 10 s `ui/initialize` timeout, a `tools/call` helper, strict
  readers for both payload shapes, catalog, course and error views, Retry,
  "All courses", in-memory cache, gated `ui/open-link`, a live region, focus
  management and host theming. No external origin, no `innerHTML`, no
  certification naming in static text. DoD: the file is under the budget
  (raw <= 40,960 B, gzip -9 <= 12,288 B) and the static scans of T5 pass.
- [ ] 2. Add `server/academy/mcp-app.mjs`: `ACADEMY_APP_URI =
  "ui://academy/v1/app.html"`, `MCP_APP_MIME` (shared with
  `progress-widget.mjs` so the MIME is defined once), `ACADEMY_APP_META` with
  `prefersBorder: true` and empty `connectDomains`, `resourceDomains`,
  `frameDomains`, `baseUriDomains`, and `registerAcademyApp(server)`, which
  puts the same `_meta` on the registration and the `contents` entry
  (depends on 1). DoD: unit tests for list, read and unknown URI pass on both
  SDK classes.
- [ ] 3. Change `server/academy/mcp.mjs`: `registerCatalogTools(server,
  catalog, { appUri } = {})`, `createAcademyMcpServer(catalog, Server, { apps
  })`, `createMcpRouter(catalog, { apps })` passing `apps` to both eras, and
  `mountAcademyMcp` reading `ACADEMY_MCP_APPS === "on"` and throwing when it is
  on without `ACADEMY_MCP`. Update the header comment (`:10-13`) (depends on
  2). DoD: `tests/academy-mcp.test.mjs`, `tests/academy-mcp-widget.test.mjs`
  and `tests/academy-mcp-protocol.test.mjs` pass unmodified; `/mcp/me` lists
  no `_meta` on its catalog tools.
- [ ] 4. Add `tests/academy-mcp-apps.test.mjs` (server contract, both eras)
  and register it in the `test:server` script of `package.json` (depends on
  3). DoD: T1-T7 pass in CI.
- [ ] 5. Add `client/src/__tests__/academyApp.test.ts` (vitest + jsdom, same
  boot technique as `progressWidget.test.ts:27-39`), with a fake host whose
  `tools/call` answers come from the real `createAcademyMcpServer` through an
  in-process SDK client, or from recorded fixtures if the client test
  environment cannot import server modules (depends on 1, 3). DoD: T8 passes.
- [ ] 6. Extend `scripts/mcp-public-smoke.mjs` with an opt-in `--apps` check
  (resource listed, MIME, CSP lists empty, tools linked), default target
  unchanged (`http://localhost:8080`) (depends on 3). DoD: passes against a
  local flag-on server; not run against production.
- [ ] 7. Write `docs/mcp-apps-conformance.md`: pinned SHA, view protocol
  `2026-01-26`, measured raw/gzip sizes and the budget, the local conformance
  procedure, the A2 host matrix with every live cell `unverified`, the A2
  OAuth re-consent cases, the remount behaviour, the open questions and the
  GO/NO-GO record. Add a pointer from `docs/mcp-public-launch.md` (depends on
  1-6). DoD: reviewed in the PR.
- [ ] 8. Independent review under `claude-review.yml` with no unaddressed
  P1/P2, then human CODEOWNER approval; merge commit, conventional subject,
  no `v` tag prefix (depends on 1-7). DoD: merged; `ACADEMY_MCP_APPS` remains
  unset in `mctl-gitops`.

## Tests

- [ ] T1. Flag off: the existing `/mcp` tests pass unchanged (no `resources`
  capability, no tool `_meta`, `listResources` rejects, `FORBIDDEN` clean) in
  both protocol eras.
- [ ] T2. Flag on, both eras: exactly two tools; each has
  `_meta.ui.resourceUri === "ui://academy/v1/app.html"`; names, titles,
  descriptions, `inputSchema` and annotations deep-equal the flag-off values.
  `initialize` (v1) and `server/discover` (v2) advertise `resources`, the
  latter with `listChanged: false`.
- [ ] T3. Flag on: `resources/list` lists exactly the App with MIME
  `text/html;profile=mcp-app` and `_meta.ui` equal to the expected object;
  `resources/read` returns the same `_meta`, the HTML starting with
  `<!doctype html>`, and a SHA-256 equal to the fixture committed with the
  test; an unknown URI is a JSON-RPC error with no contents.
- [ ] T4. Fallback: for `academy_catalog`, `academy_course` (known and unknown
  id) the tool result is deep-equal between flag off and on;
  `JSON.parse(content[0].text)` equals `structuredContent`; the result has no
  `_meta`; `not_found` is unchanged; `scripts/mcp-public-smoke.mjs` key sets
  still hold.
- [ ] T5. External dependencies and budget: the HTML matches none of
  `<script[^>]+src=`, `<link\b`, `@import`, `url\(`, `https?://` outside the
  one `ui/open-link` target, `//` protocol-relative URLs, `fetch\(`,
  `XMLHttpRequest`, `WebSocket`, `EventSource`, `innerHTML`, `eval\(`; raw
  size <= 40,960 bytes and gzip -9 <= 12,288 bytes.
- [ ] T6. Boot: `ACADEMY_MCP_APPS=on` without `ACADEMY_MCP=on` throws;
  `ACADEMY_MCP_APPS` values other than exactly `on` (`true`, `ON`, `1`) leave
  the flag off.
- [ ] T7. Guards with the flag on: method, credentials, Origin, Host,
  rate limit, body cap and exact-path checks behave as in
  `tests/academy-mcp.test.mjs:129-243`, including for `resources/read`;
  `/mcp/me` keeps exactly one resource and one linked tool.
- [ ] T8. View: handshake (`ui/initialize` with `2026-01-26`, then
  `initialized`); routing by payload shape; catalog -> course via one
  `tools/call academy_course` and back to the catalog with no further call
  (cache), and with exactly one `academy_catalog` call when the card started
  on a course; zero messages other than the bridge protocol (no model-facing
  message such as `ui/message`); `isError`, JSON-RPC error and declined call
  show an error with a working Retry; `tool-cancelled` shows a notice;
  initialize timeout shows a static notice; messages from a source other than
  `window.parent` are ignored; teardown stops all sending, and a new instance
  renders from the newly delivered result (remount), not from prior state;
  titles with markup are shown as text; unreadable counts never render as
  zero; keyboard activation of rows and buttons; focus lands on the new `<h1>`;
  the status region announces view changes; `ui/open-link` offered only with
  `openLinks`; no certification strings in the static text.
- [ ] T9. Optional browser check (if cheap): a Playwright page frames the App
  in a `sandbox="allow-scripts"` `srcdoc` iframe and repeats the navigation
  and remount steps of T8.

## Rollback

Everything is behind `ACADEMY_MCP_APPS`, default off and not set in
`mctl-gitops` (`services/labs/mctl-academy/values.yaml` has no such key), so
merging changes nothing in production. If a later, separately approved flag
flip misbehaves, remove `ACADEMY_MCP_APPS` from `env:` through
`mctl_deploy_service action=update-config`; `/mcp` returns to the exact
current contract because the flag-off tests pin it. If the release itself is
faulty, revert the merge commit and release the next patch tag, or roll back
to `0.1.124` with `mctl_rollback_service`. No data, migration, auth or client
registration is involved.
