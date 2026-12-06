# Tasks: issue-1599-test-pa-prove-tracing-leakage-default-of

- [ ] 1. Re-pin line references to current `main`. Confirm `AdmitToolCall`, `spanStage`, `Setup` and both
  `main.go` tracer blocks still match the design. — DoD: any drift is noted in the commit message.
- [ ] 2. `internal/telemetry`: extract `newExporter` and add the shared constructor (production options; only
  queue, batch, interval and timeout are parameters). `Setup` uses it. — DoD: existing `internal/telemetry` tests
  pass, and no behaviour changes.
- [ ] 3. Wiring helpers: `cmd/server` `paTracer(...)` and the `internal/agentworker` env-based helper. Both
  `main.go` files call only them. — DoD: `go build ./...` passes, and `main` has no direct `telemetry.Setup`.
- [ ] 4. V1(b) fix: `errored = res == ResultDenied` in `RunLoop.AdmitToolCall`. — DoD: V1 green, red with the
  fix reverted.
- [ ] 5. V2 fix: `spanStage` does not mark `approval_pending` as Error. — DoD: V2 green, red with the fix
  reverted.
- [ ] 6. Shared test helpers (depends on 2): recording fakes, `assertRunSpans` (the common span rules), a
  distinctive-id fixture builder, and a dialect assertion for postgres legs. — DoD: used by tasks 7-11, and the
  assertion red when a postgres leg is wired to the SQLite store.
- [ ] 7. V1, V2, V3, V15 tests in `internal/pa` (depends on 4, 5, 6), with worker-span assertions. — DoD: green on
  SQLite, and the V1, V2, V3 and V15 mutations of requirements.md each proven red.
- [ ] 8. V4 and V5 tests (depends on 2, 6). — DoD: V4 stable over SQLite `-race` runs split as `-count=5` ×4 and
  red with a blocking export; V5 red when the claim is refused on a parse failure.
- [ ] 9. V6 tests (depends on 3): `TestPATracer_DisabledIsNil` (four configurations × two binaries, plus the AST
  check of both `main.go` files) and `TestPAE2E_TracingOffOpensNoConnection` in `cmd/server` via
  `forEachPAStore`. — DoD: red when the `Enabled()` guard is removed and red when `main` bypasses the helper, for
  each binary. Include the check that shutdown returns within its deadline against the blackhole collector.
- [ ] 10. V7 golden table (depends on 2, 6): every case listed in requirements.md × three tracer modes, literal values, and the #1596
  comment on the claim-failure rows. — DoD: red under tracing only for a changed release mode and for a changed
  refusal stop label.
- [ ] 11. V8 (depends on 6): `MCTL_TEST_PA_TRACER` switch helper per wired package, `Ratio: 1`, one demonstration
  test per wired package logging `recorded_spans=N`, `internal/db` named as tracer-less. Wrap the twelve existing
  `TestSpans_*` tests in dialect subtests. — DoD: red per wired package with the switch on and the recorder not
  wired.
- [ ] 12. Guard script `scripts/pa-test-guard` with `required.txt` (`package TestName store|plain`) and a `-demo`
  mode, with `demo.txt`. — DoD: prints one result line per entry and subtest, and implements every failure rule,
  including: package-level skips are not failures, and `-demo` ignores skips.
- [ ] 13. Guard Go test (depends on 12): synthetic skipped subtest, missing postgres pass, empty list, absent
  test, right name in the wrong package, build failure, truncated output, a package-level skip (accepted), all good. — DoD: each bad input
  rejected; red when acceptance is forced.
- [ ] 14. `build.yml`: add the three steps inside job `test` (guarded `-json` run with `pipefail`; blackhole
  `-race -count=20`; V8 record-mode run with `-demo`). — DoD: YAML valid; steps sit in the required job.
- [ ] 15. Final commit message: commands, mutations and SQLite results; any renamed or merged test mapped; a note
  that PostgreSQL and the whole-package V8 run are left to CI and the operator agent run; `Refs #1597`, `Refs
  #1582`, `Refs #1566`.

## Tests

- [ ] T1. `TestSpans_DeniedTool` (a, b, c) — sqlite/postgres.
- [ ] T2. `TestSpans_ApprovalPending` — sqlite/postgres.
- [ ] T3. `TestSpans_TurnTimeout` — sqlite/postgres.
- [ ] T4. `TestSpans_NoLeakage` — sqlite/postgres. Red: trace id in one body; `traceparent` on one request; a
  free-form attribute value.
- [ ] T5. `TestSpans_BlackholeCollectorRunLoopUnchanged` — sqlite/postgres, `-race -count=20` in CI.
- [ ] T6. `TestSpans_SetupFailureAndBadContextUnchanged` — sqlite/postgres.
- [ ] T7. `TestPATracer_DisabledIsNil` (plain) and `TestPAE2E_TracingOffOpensNoConnection` (store).
- [ ] T8. `TestSpans_GoldenControlTable` — sqlite/postgres.
- [ ] T9. V8 demonstration tests per wired package, and the twelve existing `TestSpans_*` tests as dialect
  subtests.
- [ ] T10. Guard script Go test against synthetic `go test -json` outputs.

The implementer runs targeted `-run` commands per package (each under 300 s) and proves red and green on SQLite
only. PostgreSQL is proven by the required CI `test` job and by the named operator agent run, which records its
results on the pull request.

## Rollback

Revert the single pull request (merge commit). The production changes are two span-status flags, a refactor of
exporter construction with identical options, and wiring helpers. Tracing is off in every deployed environment,
so a revert has no runtime effect. Reverting also removes the new CI steps and the guard. No data or migration to
undo.
