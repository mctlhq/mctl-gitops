# Tasks: issue-1609-test-pa-span-status-fixes-tool-and-turn

Constraints for every task: 300 s per command, 5400 s envelope; `-run` and one package per command; never `-race`
over all of `internal/pa` or `cmd/server`; compile in pieces from a cold cache; SQLite only locally (no
PostgreSQL, no `TEST_DATABASE_URL`); no new `t.Skip`, no sleeps as synchronisation, synthetic fixtures only
(`alice`, `bob`); commit after each completed criterion and record commands, mutations and results in the commit
message. Re-pin line references against current `main` first.

- [ ] 1. Dialect helpers and assertion - add `requireDialect` in package `pa_test` (used by `forEachDialect`) and
  package `pa` (used by `onDialects`); add `assertRunShape` in `spans_test.go`. DoD: existing callers of
  `forEachDialect`/`onDialects` still pass on SQLite; wiring the postgres leg to the SQLite store fails the
  assertion (shown by a temporary local mutation, noted in the commit).
- [ ] 2. Convert the six `spans_test.go` tests (depends on 1) - `newSpanRig` takes a `*db.Store`; each test runs
  under `forEachDialect`. DoD: `go test -run 'TestSpans_(RunWithToolTree|NoToolAndUnsampled|FailedRun|ConcurrentWorkerIsolation|ToolDispatchResultIsTheCall|WorkerJobContextCarriesNoSpan)$' ./internal/pa/`
  passes for `/sqlite`; `/postgres` skips locally only. Commit.
- [ ] 3. Convert the six `trace_test.go` tests (depends on 1) - wrap in `onDialects` + `newRunLoopHarnessOn`. DoD:
  targeted run green on SQLite. Commit (V8 conversion).
- [ ] 4. V1 fix + `TestSpans_DeniedTool` (depends on 2) - `AdmitToolCall` passes `res == ResultDenied` as
  `errored`; test cases (a), (b), (c). DoD: green; red with `connector/dispatch.go` initial `toolResult` set to
  `ok` (case a) and with the fix reverted (case b); both reverted to green. Commit.
- [ ] 5. V2 fix + `TestSpans_ApprovalPending` (depends on 2) - `spanStage` excludes `PAResultApprovalPending` from
  Error. DoD: green; red with the server result changed to `ok` and with the worker fix reverted. Commit.
- [ ] 6. `TestSpans_TurnTimeout` (depends on 2) - 503 on `PARouteTurn` until the deadline; model deadline case.
  DoD: green; red with the `turn_timeout` reason dropped and with `PAResultTimeout` removed from
  `paSpanResults`. Commit.
- [ ] 7. Guard program `scripts/pa-test-guard/` (`main.go`, `required.txt`, `main_test.go`). DoD: `required.txt`
  lists the 15 `internal/pa` tests above as `store`, all existing at merge; `go test ./scripts/pa-test-guard/`
  green; each bad synthetic input shown accepted when its check is removed (mutation per case, noted). Commit.
- [ ] 8. `.github/workflows/build.yml` step inside job `test` (depends on 7) - `set -euo pipefail`; `go test
  -count=1 -json -timeout 20m -run <filter> ./internal/pa/... ./internal/db/ ./internal/agentworker/ ./cmd/... |
  go run ./scripts/pa-test-guard -list scripts/pa-test-guard/required.txt`. DoD: the guard test asserts every
  list name matches the workflow's `-run` filter; locally the step fails (postgres skip) without
  `TEST_DATABASE_URL`, as intended. Commit.
- [ ] 9. Findings - compare `TestSpans_FailedRun` under `-race -count=5` (split runs) on this branch vs `main` on
  SQLite and report in the final commit message; report any other criterion failure as a finding, not a fix.
  Final commit message maps any renamed or merged test.

## Tests

- [ ] T1. `TestSpans_DeniedTool/{sqlite,postgres}` (V1 a, b, c).
- [ ] T2. `TestSpans_ApprovalPending/{sqlite,postgres}` (V2).
- [ ] T3. `TestSpans_TurnTimeout/{sqlite,postgres}` (V3).
- [ ] T4. The twelve converted `TestSpans_*` with `sqlite` and `postgres` first-level subtests and a dialect
  assertion (V8 conversion).
- [ ] T5. `scripts/pa-test-guard` Go tests: skipped subtest, missing postgres pass, empty list, listed test absent,
  right name in wrong package, build failure, truncated output, all good.
- [ ] T6. CI: the required `test` job green with the new step; PostgreSQL red/green mutations and the guard's
  `PASS` lines are recorded on the pull request by the named operator agent run (not an implementer task).

## Rollback

Revert the single pull request (merge commit) with `git revert -m 1 <merge>`. The production changes only alter
span status when tracing is enabled, which it is not in any deployed environment, so a revert has no runtime
effect beyond the preview redeploy that every merge to `main` triggers. If only the CI step misbehaves, revert the
`build.yml` hunk; the tests and guard program remain harmless.
