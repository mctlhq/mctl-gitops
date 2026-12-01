# Tasks: issue-1609-test-pa-span-status-fixes-tool-and-turn

Constraints for every task: 300 s per command, 5400 s envelope; `-run` and one package per command; never `-race`
over all of `internal/pa` or `cmd/server`; SQLite only locally (no
PostgreSQL, no `TEST_DATABASE_URL`); no new `t.Skip`, no sleeps as synchronisation, synthetic fixtures only
(`alice`, `bob`); commit after each completed criterion and record commands, mutations and results in the commit
message. Re-pin line references against current `main` first. From a cold cache precompile in pieces so that no
command exceeds 300 s. The only exceptions to one package per command are the guarded step of task 8
and its per-tree precompile commands. Never `newPostgresTestStore`, the default schema, or the `internal/pa/connection`
and `internal/pa/linking` helpers.

- [ ] 1. Dialect helpers and assertion - add `requireDialect` in package `pa_test` (used by `forEachDialect` and
  the inner-case store helper) and package `pa` (used by the factory of `onDialects`); `onDialects` fails a leg
  that obtained no store; add `AssertRunShape` in a package `pa` `_test.go` file. DoD: existing callers of
  `forEachDialect`/`onDialects` still pass on SQLite; wiring the postgres leg to the SQLite store fails the
  assertion, shown for `forEachDialect` and for `onDialects` (temporary local mutations, noted in the commit).
- [ ] 9. `TestSpans_FailedRun` race (do before task 2) - build the `main` binary before editing any file: `go build -race ./internal/pa` first if the cache is cold, then `go test -race -c -o <scratch>/pa-main.race ./internal/pa`. Run the binaries from `internal/pa`. FailedRun: `-test.run '^TestSpans_FailedRun$'`, 40 separate processes with `-test.count=2` (two invocations in one process, the shape CI has after conversion; locally the `/postgres` leg skips) and then 40 with `-test.count=1`, on unmodified `main`; after task 2 the same on the converted test on this branch (SQLite). Run at most 10 processes per command, the command under `timeout 280`, each process with `-test.timeout 25s`. Once tasks 4 and 6 exist, repeat `TestSpans_DeniedTool` and `TestSpans_TurnTimeout`, each as 8 processes with `-test.count=10` (80 runs each), one process per command, `-test.timeout 250s`. Rebuild a binary only when the code under test changed. A timeout is counted as a failure of its own kind, not retried. Diagnosis is limited to 900 s of wall time after the `main` counts; then record "not established". All of task 9 is limited to 2400 s: when reached, record the counts that ran and mark the rest "not run" (never passed); fewer than 40 FailedRun `-test.count=2` processes on `main` or on the branch means the final commit message says the pull request is not mergeable until the owner decides. If `main` shows no failure in a shape, say so; the branch count of that shape then proves no fix.
  DoD: counts, the race report and the root cause (or "not established") are in the final commit message; handled exactly as design.md "Platform impact" says. A failure of a test written in this slice caused by that test is fixed in it; any other criterion failure is reported as a finding, not a fix. The final commit message maps any renamed or merged test.
- [ ] 2. Convert the six `spans_test.go` tests (depends on 1 and on the `main` measurement and diagnosis of 9) -
  `newSpanRig` takes a `*db.Store`; each test runs under `forEachDialect`, each inner case on its own new store;
  whole-run cases call `AssertRunShape`. DoD:
  `go test -run 'TestSpans_(RunWithToolTree|NoToolAndUnsampled|FailedRun|ConcurrentWorkerIsolation|ToolDispatchResultIsTheCall|WorkerJobContextCarriesNoSpan)$' ./internal/pa/`
  passes for `/sqlite`; `/postgres` skips locally only. Commit.
- [ ] 3. Convert the six `trace_test.go` tests (depends on 1) - wrap in `onDialects` + `newRunLoopHarnessOn`; every
  inner case calls `store(t)`, none calls `newRunLoopHarness` or `newStore`; whole-run cases call `AssertRunShape`.
  DoD: targeted run green on SQLite. Commit (V8 conversion).
- [ ] 4. V1 fix + `TestSpans_DeniedTool` (depends on 2) - `AdmitToolCall` passes `res == ResultDenied` as
  `errored`; test cases (a), (b) (through `PAWorker.Loop`) and (c) (direct request to the tool route). DoD:
  green; red with `connector/dispatch.go` initial `toolResult` set to `ok` (case a) and with the fix reverted (case b); both reverted to green. Commit.
- [ ] 5. V2 fix + `TestSpans_ApprovalPending` (depends on 2) - `spanStage` excludes `PAResultApprovalPending` from
  Error; extend the approval test helpers as design.md section 3 says. DoD: green; red with the server result
  changed to `ok` and with the worker fix reverted. Commit.
- [ ] 6. `TestSpans_TurnTimeout` (depends on 2) - 503 on `PARouteTurn` until the deadline (offset `PAWorker.Now`);
  model deadline case; both through `PAWorker.Loop`. DoD: green; red with the `turn_timeout` reason dropped and
  with `PAResultTimeout` removed from `paSpanResults`. Commit.
- [ ] 7. Guard program `scripts/pa-test-guard/` (`main.go`, `required.txt`, `main_test.go`). DoD: `required.txt`
  lists the 15 `internal/pa` tests above as `store`, all existing at merge; `go test ./scripts/pa-test-guard/`
  green; each bad synthetic input shown accepted when its check is removed (mutation per case, noted); synthetic
  inputs include a package-level skip of an unlisted no-test-files package (accepted), a malformed list line and an
  unknown list kind (rejected); each bad input is built so that only the check under test rejects it, and the test
  asserts the reason. Commit.
- [ ] 8. `.github/workflows/build.yml` step inside job `test` (depends on 7) - `set -euo pipefail`; `go test
  -count=1 -json -timeout 20m -run <filter> ./internal/pa/... ./internal/db/ ./internal/agentworker/ ./cmd/... |
  go run ./scripts/pa-test-guard -list scripts/pa-test-guard/required.txt`. DoD: the guard test asserts every
  list name matches the workflow's `-run` filter and fails if the step or filter is not found; the step has no `if:`
  and no `continue-on-error`, existing steps are unchanged; precompile first, one command per tree
  (`go test -run '^$' ./internal/pa/...`, then `./internal/db/`, `./internal/agentworker/`, `./cmd/...`); locally
  the step fails (postgres skip) without `TEST_DATABASE_URL`, as intended; if it does not fit 300 s, say so and
  leave it to CI. Commit.

## Tests

- [ ] T1. `TestSpans_DeniedTool/{sqlite,postgres}` (V1 a, b, c).
- [ ] T2. `TestSpans_ApprovalPending/{sqlite,postgres}` (V2).
- [ ] T3. `TestSpans_TurnTimeout/{sqlite,postgres}` (V3).
- [ ] T4. The twelve converted `TestSpans_*` with `sqlite` and `postgres` first-level subtests and a dialect
  assertion (V8 conversion).
- [ ] T5. `scripts/pa-test-guard` Go tests: skipped subtest, missing postgres pass, empty list, listed test absent,
  right name in wrong package, build failure, truncated output, malformed list line, unknown list kind, all good
  (including an unlisted no-test-files package skip).
- [ ] T6. CI: the required `test` job green with the new step. Not an implementer task: the named operator agent run
  records on the pull request the PostgreSQL red/green mutations (V1, V2, V3 both each, and CI-2), the run link, the
  guard's `PASS` lines with no skip, the proof that the step goes red without `TEST_DATABASE_URL`, `Refs` to #1582
  and #1566 and the open boxes, as a condition of the owner's merge GO.

## Rollback

Revert the single pull request (merge commit) with `git revert -m 1 <merge>`. The production changes only alter
span status when tracing is enabled, which it is not in any deployed environment, so a revert has no runtime
effect beyond the preview redeploy that every merge to `main` triggers. If only the CI step misbehaves, revert the
`build.yml` hunk; the tests and guard program remain harmless.
