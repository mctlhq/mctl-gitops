# Tasks: issue-704-p0-academy-a1-native-mcp-apps-public-cat

One bounded implementation PR in mctl-academy, default-off behind
`ACADEMY_MCP_APPS`, implemented in a working session under the owner GO of
2026-12-05 (not by a DevLoop implementer). Enabling the flag is a separate
mctl-gitops PR after release and smoke.

- [ ] 1. `server/academy/catalog-widget.html`: the View (both screens, bridge,
  `serverTools` gating, error/unreadable states, accessibility). DoD: client
  tests T7 pass.
- [ ] 2. `server/academy/catalog-widget.mjs` and the `mcp.mjs` / `app.mjs`
  changes. DoD: T1-T6 pass; existing `/mcp` and `/mcp/me` suites unmodified.
- [ ] 3. `tests/academy-mcp-apps.test.mjs`, added to `test:server`. DoD: green
  in CI; at least the flag gating and the no-external-reference scan are shown
  to fail when the property is broken.
- [ ] 4. `scripts/mcp-public-smoke.mjs --apps on|off --personal on|off`.
  DoD: all four combinations pass against a local boot with matching flags, and
  a wrong expectation fails.
- [ ] 5. `docs/mcp-apps-conformance.md` (sizes, host matrix as `NOT_RUN`,
  re-consent test-case table) and the header comment of `mcp.mjs`. DoD:
  reviewed in the PR.
- [ ] 6. PR, Claude review of the head without P1/P2, CI green, merge, release,
  deploy with the flag off, smoke `--apps off --personal on`.
- [ ] 7. mctl-gitops PR setting `ACADEMY_MCP_APPS: "on"` (quoted), then smoke
  `--apps on --personal on`. On any regression: revert the gitops change first.
- [ ] 8. Read-only live check in Claude and ChatGPT: render, open a course,
  back, whether navigation controls appear (`serverTools`); watch
  `[rate-limit] rejected POST /mcp`. Rollback triggers are in
  `docs/mcp-apps-conformance.md`.

## Tests

- [ ] T1. Flag off: existing suites pass unchanged (no `resources`, no `_meta`).
- [ ] T2. Flag on, both eras: exactly two tools, each with
  `_meta.ui.resourceUri`; annotations and input schemas unchanged.
- [ ] T3. Flag on, both eras: exactly one resource with the MIME;
  `resources/read` returns the file with empty CSP lists; unknown URI errors.
- [ ] T4. Tool results byte-identical between flag off and on, `not_found`
  included.
- [ ] T5. HTML static scan and size budget (32 KiB raw, 10 KiB gzip).
- [ ] T6. Guards identical with the flag on; `/mcp/me` unchanged;
  `ACADEMY_MCP_APPS=on` without `ACADEMY_MCP=on` refuses to boot.
- [ ] T7. View: handshake and handshake silence, routing, navigation and back
  via `tools/call` with one call per activation and reuse, no navigation without
  `serverTools`, "Show courses", error and retry, cancellation, unreadable
  payload, host echo ignored after navigation, teardown, remount, foreign source
  ignored, titles as text, `openLinks` gating and URLs, live status, focus.

## Rollback

Set `ACADEMY_MCP_APPS` to `"off"` in
`platform-gitops/services/labs/mctl-academy/values.yaml` via PR. No data,
migration or auth state is involved.
