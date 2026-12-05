# Tasks: issue-706-academy-a3-personal-dashboard

One implementation PR in mctl-academy, default off behind
`ACADEMY_MCP_DASHBOARD`, based on main after PR #730 and the A2 decision (open
question 1). No migration, dependency, scope, consent, PRIVACY, limit or pool
change. `progress-widget.*`, `catalog-widget.*` and `/mcp` are not changed.

- [ ] 1. `shared/progress.mjs` and `.d.mts`: add `recommendDomain`; use it in
  `client/src/dashboard/DashboardScreen.vue`. DoD: unit tests for ratio order,
  weight tie, id tie, all solved, empty scope; existing DashboardScreen tests
  pass unmodified.
- [ ] 2. Before changing server code, commit a fixture of the flag-off
  `/mcp/me` answers (`tools/list`, `resources/list`, `resources/read`, one
  progress result), both eras, generated from the base revision. DoD: a test
  compares byte for byte and is green on the base.
- [ ] 3. Add `server/academy/dashboard-widget.html` per design "The view".
  DoD: within budget; static scan finds no `<script src`, `<link`, `@import`,
  `url(`, `fetch(`, `XMLHttpRequest`, `innerHTML`, `localStorage`,
  `sessionStorage`, `ui/message`, `ui/update-model-context`.
- [ ] 4. Add `server/academy/dashboard-widget.mjs`; wire `dashboard` through
  `progress-tool.mjs`, `mcp-me.mjs`, `app.mjs`, with the two fixed log lines
  (depends on 1-3). DoD: existing server tests pass unmodified.
- [ ] 5. `tests/academy-mcp-dashboard.test.mjs`, added to `test:server`
  (depends on 4):
  - flag unset, `"true"`, `"ON"`: equals the task 2 fixture;
  - flag on: three tools, new URI linked, both resources readable, URI to
    SHA-256 pinned, sizes within budget, `content`/`structuredContent` equal to
    flag-off, only the recommendation `_meta` added;
  - flag on with AUTH off: boots, `/mcp/me` is 404, one warning line;
  - `/mcp` identical with the flag on and off;
  - `userId` or any extra argument refused with no read; two learners each get
    only their own numbers and recommendation;
  - revoke, then the next `tools/call` and `resources/read` are 401; account
    deletion likewise; after `DELETE /api/attempts` a successful read shows
    zeros;
  - failed read and invalid index give `progress_unavailable`, no
    recommendation;
  - no response contains a question id, stem, explanation or user id; no new
    log content.
- [ ] 6. Parity (depends on 1, 4): extend `tests/fixtures/progress-parity.json`
  with domain weights and the expected recommendation, with ties, a retired row
  and a newer wrong answer after a right one; assert it in T14 and in
  `progressParity.test.ts`. DoD: both sides assert the same domain and
  per-domain open mistakes.
- [ ] 7. `client/src/__tests__/dashboardWidget.test.ts` (jsdom, simulated host,
  as `catalogWidget.test.ts` of #730; depends on 3): handshake; no call on
  mount; without `serverTools`/`openLinks`; open course; load all with one call
  in flight, cap 10, stop at first failure, remaining "Not loaded"; each
  invariant violation, wrong course id, error, decline and timeout show no
  numbers; Refresh failure leaves no old value; late and echoed results
  ignored; missing recommendation `_meta` shows nothing; hostile titles stay
  text; exact link URLs; teardown. DoD: green.
- [ ] 8. Prove detectors red: remove the flag gate, break the recommendation
  tie-break, render a failed course as zero. DoD: each turns a test red;
  recorded in the PR.
- [ ] 9. Image smoke (`scripts/ci-image-smoke.sh`): boot once with AUTH on and
  the dashboard flag on, once with the flag on and AUTH off. DoD: CI green.
- [ ] 10. Docs: `docs/mcp-personal-dashboard.md` (flag, URI, sizes, load
  budget, live matrix with every cell NOT_RUN, rollback), one line in
  `docs/mcp-release-runbook.md` (flag is inert without AUTH). DoD: reviewed in
  the PR.
- [ ] 11. Optional check, recorded not gated: drive the view in a headless
  browser against the official `AppBridge`, as for #730.
- [ ] 12. After merge and release, under the owner's rules: deploy flag-unset,
  smoke; separate mctl-gitops PR for `ACADEMY_MCP_DASHBOARD: "on"` (open
  question 2); live read-only check in Claude and ChatGPT with rows recorded in
  `docs/mcp-public-launch.md`. DoD: PASS/FAIL/NOT_RUN with evidence, no personal
  data in the repository.

## Test commands

`bun run test:server` (PostgreSQL 16/17 as in CI), client vitest, lint, format,
typecheck, `node scripts/mcp-public-smoke.mjs <url> --apps on|off --personal on`
(options from #730).
