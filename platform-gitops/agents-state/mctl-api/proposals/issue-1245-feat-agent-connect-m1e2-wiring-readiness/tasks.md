# Tasks: issue-1245-feat-agent-connect-m1e2-wiring-readiness

- [ ] 1. Add `cmd/api/collab_options.go` with `collabEnv` and `collabEnvFromLookup` (`COLLAB_ENABLED`,
  `COLLAB_UI_ENABLED`, `COLLAB_DB_URL` falling back to `AUDIT_DB_URL`, `COLLAB_UI_CLIENT_ID`,
  `COLLAB_UI_CLIENT_SECRET`). Add a `config.validate` rule that refuses `COLLAB_ENABLED=true` when no DB URL
  resolves. — DoD: unit tests cover the exact-`true` parsing, the fallback and the refusal.
- [ ] 2. Build the collaboration store in `cmd/api/main.go` with `initStore(..., "collaboration", ...)` and
  `collab.NewStore(ctx, url, collab.WithOwnerRoleReader(gitReader))`, only when enabled, with `defer Close()`.
  (depends on 1) — DoD: a failure is logged and listed in `storeFailures`; when disabled no store is built.
- [ ] 3. Rework `configureConnect` in `cmd/api/connect.go` to take `connectInputs`, add the pure
  `deriveConnectReady`, return `(routes, store, err)`, log one reason line, and refuse to return ready with a nil
  store. Update `cmd/api/connect_test.go`. (depends on 2) — DoD: collision checks unchanged; the default input is
  not ready; `main.go` sets `Options.CollabStore` from the returned store.
- [ ] 4. Add `collabPagesOptions` to `cmd/api/collab_options.go` (mirroring `deployApprovalOptions`) and set
  `Options.CollabPages` in `main.go`. (depends on 3) — DoD: nil unless ready and `COLLAB_UI_ENABLED=true`;
  missing items are logged by name; a compile-time check confirms `*collab.Store` satisfies
  `api.CollabPageStore`.
- [ ] 5. Helm: add `COLLAB_ENABLED: "false"` and `COLLAB_UI_ENABLED: "false"` to `helm/values.yaml` with an
  env-contract comment (secret delivery through `envFromSecret`), regenerate
  `helm/testdata/default-deployment.golden.yaml`, and add a render test. — DoD: `go test ./helm/` passes.
- [ ] 6. Add the `requireDB` helper behind `COLLAB_E2E_REQUIRE_DB=1` to the collab Postgres tests in
  `internal/collab`, `internal/api` and `internal/mcp` and to the new boot test, plus a Make target
  `test-collab-e2e`. — DoD: with the variable set and no DB, the tests fail; without it, today's skip behaviour
  is unchanged.
- [ ] 7. Add the boot-level test `cmd/api/connect_boot_test.go` (tool-to-REST round trip through the router as
  `main.go` builds it). (depends on 3, 4, 6) — DoD: passes against `TEST_DATABASE_URL`.
- [ ] 8. Do the final T13 mutation run: apply each listed mutation by hand, run the suites, revert, and record the
  failing tests. (depends on 7) — DoD: a table is appended to `docs/collaboration.md`.
- [ ] 9. Append the M1e2 sections to `docs/collaboration.md`: env and readiness, tools and scopes, client
  connection, onboarding steps (targets marked unmeasured), the M2/M3 fence contract, and the T1-T17 matrix by Go
  test name (T10 cites M1c, M1d and M1e1; "#1242: not covered"). (depends on 7, 8) — DoD: the first 77 lines are
  unchanged; every cited test name exists (`go test -list`).
- [ ] 10. Add the pilot record template `docs/collaboration-pilot-record.md`. — DoD: the template is committed;
  no live run was performed.
- [ ] 11. Run the end-to-end suite (`make test-collab-e2e`) with `TEST_DATABASE_URL` and run `make test`,
  `go vet` and `golangci-lint`. Record the pass and skip counts in the PR body. (depends on all) — DoD: 0 skips
  in the collab end-to-end run; CI green.

## Tests

- [ ] T1. `TestDeriveConnectReady`: a table over the enabled, principal-mode and store/error combinations. Ready
  only for all-true with a store; the reason string matches the first failing condition.
- [ ] T2. `TestConfigureConnectIsNotReadyByDefault` (updated): empty inputs give not ready, and the Connect host
  answers 503.
- [ ] T3. `TestConfigureConnectRefusesCollisions` (updated): the collision refusals are unchanged.
- [ ] T4. `TestConfigureConnectNeverReadyWithoutStore`: enabled, principal mode and a nil store give not ready.
  No input combination yields `Ready` true with a nil store.
- [ ] T5. `TestCollabEnvFromLookup` and `TestConfigValidateCollabNeedsDB`.
- [ ] T6. `TestCollabPagesOptions`: nil when the UI flag is off; nil with the missing items logged; full struct
  when complete.
- [ ] T7. `TestConnectBootToolToREST` (Postgres): `mctl_create_collab_project` then
  `mctl_list_collab_projects` over `/mcp` on the Connect host round-trips through REST and the store. This is the
  M1 T1 end-to-end anchor.
- [ ] T8. `TestConnectBootDarkByDefault`, `TestConnectBootNotPrincipalMode`, `TestConnectBootStoreFailure`
  (bad DSN: `/readyz` not ready with "collaboration", Connect host 503).
- [ ] T9. Helm: the default render has both flags `"false"` and no `COLLAB_UI_CLIENT_SECRET` value; the golden
  file matches.
- [ ] T10. End-to-end run with `COLLAB_E2E_REQUIRE_DB=1`: zero skips; the counts are recorded in the PR.
- [ ] T11. Final T13 mutation run documented, and the T1-T17 matrix names resolve with `go test -list`.

## Rollback

Revert the merge commit. The defaults are dark, so no environment depends on the new wiring. If an environment
has enabled `COLLAB_ENABLED` out of band, set it back to `"false"` (or remove it) in that service's values in
mctl-gitops first: Connect returns to 503 and the store is not built. The `collab_*` tables, if they were
created, are left in place; they are inert without the store and need no down-migration.
