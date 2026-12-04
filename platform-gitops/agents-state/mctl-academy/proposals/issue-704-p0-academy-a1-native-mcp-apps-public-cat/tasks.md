# Tasks: issue-704-p0-academy-a1-native-mcp-apps-public-cat

One bounded implementation PR, default-off behind `ACADEMY_MCP_APPS`. No
deploy, no gitops change, no auth/scope change, no live host probe. M0 #683
and #672 are independent and are not touched.

- [ ] 1. Pin the upstream inputs. Choose the ext-apps version (npm `2.0.4`
  vs GitHub `v2.1.0`), vendor `app-with-deps` under `client/mcp-app/vendor/`
  with its version and SHA-256 recorded, and pin the Apps spec revision
  `2026-01-26`. DoD: the versions and hashes are written in
  `docs/mcp-apps-conformance.md`, and a test fails if the vendored file
  hash changes.
- [ ] 2. Measure and fix the budget (depends on 1). Build a throwaway View
  with Vue runtime + the vendored bridge, and record raw/gzip for the bridge
  alone, the Vue alone and the total. DoD: the numbers are recorded in the
  doc. The gates are raw <= 200 KiB and gzip <= 64 KiB, or a revised budget
  is signed off by the owner in the PR. If gzip exceeds 64 KiB, fall back to
  vanilla TS, then to a hand-rolled bridge with written justification.
- [ ] 3. Verify how SDK `1.32.2` declares `io.modelcontextprotocol/ui`. DoD:
  either `initialize` advertises the extension, or the gap is documented and
  a test asserts the chosen behaviour.
- [ ] 4. Add `server/academy/mcp-app.mjs`: `MCP_APP_URI`, `MCP_APP_MIME`,
  `loadMcpApp` (fail-closed sha256/bytes check like `catalog.mjs:70-79`) and
  `registerMcpAppResource`, whose CSP lists in `_meta.ui.csp` are empty
  (depends on 3). DoD: unit tests for load/tamper/missing and read/unknown URI.
- [ ] 5. Change `server/academy/mcp.mjs`. `registerCatalogTools(server,
  catalog, { appUri })` adds `_meta.ui.resourceUri` only when `appUri` is
  given. `createAcademyMcpServer` registers the resource when the App is
  loaded. `mountAcademyMcp` reads `ACADEMY_MCP_APPS` and refuses the flag
  without `ACADEMY_MCP`. Update the header comment `:9-13` (depends on 4).
  DoD: the existing `tests/academy-mcp.test.mjs` passes unmodified, and
  `/mcp/me` tools still have no `_meta`.
- [ ] 6. Build the View in `client/mcp-app/` (Vue, no router, no `@mctlhq/ui`,
  no CDN, no web fonts, inline SVG icons). It routes on the payload shape,
  navigates via `app.callServerTool`, provides the error and retry view,
  rebuilds on remount, uses host theme variables with local defaults, and
  meets the accessibility rules (depends on 1, 2). DoD: vitest View tests pass.
- [ ] 7. Add `client/vite.mcp-app.config.ts` and `scripts/build-mcp-app.mjs`.
  The output is one inlined HTML file in `server/generated/mcp-app.html` plus
  `mcp-app.manifest.json` (sha256, bytes, gzipBytes). The build fails on any
  external URL or a budget breach. Wire `build:mcp-app` in
  `client/package.json` and the `Dockerfile` (depends on 6). DoD: the
  `docker build` output contains the artefact, and `client/dist` does not.
- [ ] 8. Add the contract tests in `tests/academy-mcp-apps.test.mjs` and add
  them to `test:server` (depends on 5, 7). DoD: all tests T1-T9 below pass in CI.
- [ ] 9. Add the local reference host and the conformance PoC:
  `e2e/mcp-app-host/` (Playwright) and `scripts/mcp-apps-conformance.mjs`,
  local only (depends on 7). DoD: the PoC passes against `localhost`, and the
  script refuses a non-loopback URL unless `--i-have-authorization` is passed.
- [ ] 10. Write `docs/mcp-apps-conformance.md`: the pinned versions, budget
  measurements, host matrix (ChatGPT, Claude, Cursor, Grok Chat Web vs Bot,
  CLI, Workspace) with every live cell `unverified`, the A2 OAuth re-consent
  test-case table (planning only), and the explicit GO/NO-GO record. DoD:
  the doc has been reviewed in the PR.
- [ ] 11. Get an independent review of the proposal and the PR under
  `claude-review.yml`, with no unaddressed P1/P2, followed by a human
  CODEOWNER approval. DoD: merged with a merge commit. The flag stays off in
  `mctl-gitops`.

## Tests

- [ ] T1. Flag off: `tests/academy-mcp.test.mjs` passes unchanged (no
  `resources` capability, no `_meta`, `listResources` rejects).
- [ ] T2. Flag on: `tools/list` returns exactly `academy_catalog` and
  `academy_course`. Each has `_meta.ui.resourceUri === "ui://academy/v1/app.html"`.
  Annotations and `inputSchema` are unchanged.
- [ ] T3. Flag on: `resources/list` returns exactly one resource with MIME
  `text/html;profile=mcp-app`. `resources/read` returns the HTML whose sha256
  equals the manifest, with empty `_meta.ui.csp` domain lists. An unknown URI
  is an error.
- [ ] T4. Fallback: tool results are byte-identical between flag off and on,
  `JSON.parse(content[0].text)` deep-equals `structuredContent`, and
  `not_found` is unchanged.
- [ ] T5. External dependencies: a static scan of the HTML finds no external
  URL, stylesheet link, preconnect, script src or font. The only network
  primitives allowed are those in the hash-allowlisted vendored bridge.
- [ ] T6. Boot: a missing or tampered artefact, or `ACADEMY_MCP_APPS=on`
  without `ACADEMY_MCP=on`, throws at mount.
- [ ] T7. Guards: method, credentials, Origin, rate limit and body cap behave
  identically with the flag on. `/mcp/me` has no `_meta` and no resource.
- [ ] T8. View (vitest): routing by payload, navigation from catalog to course
  and back via a mocked `callServerTool` (zero model turns), the error and
  retry view, remount rebuild, keyboard order, `aria-live`, and no
  certification strings.
- [ ] T9. Reference host (Playwright): a different-origin sandboxed iframe,
  the `ui/initialize` handshake, `tool-result` delivery, `tools/call`
  proxying, navigation within one card, and teardown/remount restoration.
- [ ] T10. Build: budget gate (raw <= 200 KiB, gzip <= 64 KiB, or the signed
  revised value) and the vendored bridge hash check.

## Rollback

All changes are behind `ACADEMY_MCP_APPS`, which is default off and not set
in `mctl-gitops` `services/labs/mctl-academy/values.yaml`. Merging changes
nothing in production. If a later, separately approved flag flip misbehaves,
remove `ACADEMY_MCP_APPS` from `env:` and redeploy through
`mctl_deploy_service action=update-config`; `/mcp` then returns to the exact
current contract. If the build step itself breaks the image, revert the merge
commit and release the next patch tag. No data, migration or auth state is
involved.
