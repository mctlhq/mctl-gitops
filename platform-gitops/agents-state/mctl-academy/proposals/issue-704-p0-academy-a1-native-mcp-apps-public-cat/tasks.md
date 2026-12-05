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
- [ ] 4. `scripts/mcp-public-smoke.mjs --apps on|off`; image smoke unchanged
  unless it needs the flag-on arm. DoD: both expectations pass locally.
- [ ] 5. `docs/mcp-apps-conformance.md` (sizes, host matrix as `NOT_RUN`,
  re-consent test-case table) and the header comment of `mcp.mjs`. DoD:
  reviewed in the PR.
- [ ] 6. PR, Claude review of the head without P1/P2, CI green, merge, release,
  deploy with the flag off, smoke `--apps off`, `/mcp` and `/mcp/me` checks.
- [ ] 7. mctl-gitops PR setting `ACADEMY_MCP_APPS: "on"` (quoted), then smoke
  `--apps on`. On any regression: revert the gitops change first.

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
- [ ] T7. View: handshake, routing, navigation and back via `tools/call`, no
  navigation without `serverTools`, error and retry, unreadable payload,
  remount, foreign source ignored, titles as text, superseded response ignored.

## Rollback

Set `ACADEMY_MCP_APPS` to `"off"` in
`platform-gitops/services/labs/mctl-academy/values.yaml` via PR. No data,
migration or auth state is involved.
