# Design: issue-1609-test-pa-span-status-fixes-tool-and-turn

## Current state

Pinned to `main` `e8dd948` (merge of #1608). Line numbers are approximate and must be re-pinned by the implementer.

Server span recording (`internal/pa`):

- `internal/pa/spans.go`: `runSpans.step(job, stored, attempt, name, start, end, a, errored bool)` (line ~291)
  emits a span under the attempt with the given Error flag. `toolDone` (line ~387) closes the open
  `pa.tool.dispatch` and computes `errored := result != ResultOK && result != ResultApprovalPending` (line ~409).
  `RecordToolOutcome` (line ~433) is how the connector closes an admitted call. Result constants: `ResultDenied`,
  `ResultFenced`, `ResultApprovalPending`, etc. (lines ~76-86, `spanResults`).
- `internal/pa/runloop.go` `AdmitToolCall` (line ~1334): rejects a tool outside `job.tools` /
  `readTools`/`approveTools` with `jobs.ErrToolNotInSet` before the store and before any span. On a store refusal
  from `AdmitPAToolCall` it picks `res := ResultDenied`, or `ResultFenced` when `isStale(err)`, and calls
  `l.spans.step(..., SpanTool, ..., new(runAttrs).result(res).tool(...), false)` (line ~1353). The hard-coded
  `false` is the V1(b) defect: a `denied` result is not Error, unlike `toolDone`.
- The store cap is enforced by `UPDATE pa_jobs SET tool_calls = tool_calls + 1 ... WHERE id = $2 AND tool_calls <
  $3` (`internal/db/pa_jobs.go` line ~1031).
- `internal/pa/connector/dispatch.go` line ~459: `toolResult := pa.ResultDenied`, closed by a deferred
  `sr.RecordToolOutcome(job, toolResult)`; the downstream call records `pa.mcp.call` with `ok`/`error`/`timeout`
  (lines ~613-618). This initial value is the V1(a) red mutation target.

Worker span recording (`internal/agentworker`):

- `paspans.go`: `paSpanResults` (line 28) lists `ok, error, timeout, cancelled, denied, approval_pending`.
  `spanStage` (line ~76) starts `pa.worker.<stage>` and does `if result != PAResultOK { sp.SetStatus(codes.Error,
  "") }` (line ~93) - the V2 defect.
- `pastages.go` `observeStage` calls `spanStage`; stages `model_call`, `tool_call`, `reply_post`.
- `parunner.go`: the tool call maps `he.Stop != ""` to `PAResultDenied` (line ~968) and `PAStatusApprovalPending`
  to `PAResultApprovalPending` (line ~972); the turn gate maps to `errPATurnTimeout` -> `jobs.FailureTurnTimeout`
  (lines ~713, 772, 796).

Tests:

- `internal/pa/spans_test.go` (package `pa_test`): `newSpanRig(t, ratio, model)` hard-wires
  `newDispatchEnv(t, sqliteStore(t), pa.WithTracer(tr, ratio))` and a real `agentworker.PAWorker` against an
  `httptest.Server` whose handler is the loop and dispatcher mux. Six `TestSpans_*` live here.
- `internal/pa/trace_test.go` (package `pa`): six `TestSpans_*` built on `newRunLoopHarness`, which uses
  `newStore(t)` (SQLite, `webhook_test.go`); `newRunLoopHarnessOn(t, store, ...)` accepts a store.
- Dialect helpers: `forEachDialect` / `sqliteStore` / `postgresStore` in `dispatch_acceptance_test.go`
  (package `pa_test`, fresh schema `pa_dispatch_<n>`); `onDialects` / `newPostgresStore` in
  `outbox_probe_test.go` (package `pa`, fresh schema `pa_rl_<n>`). `postgresStore` calls `t.Skipf` when PostgreSQL
  is unreachable, and both skip when `TEST_DATABASE_URL` is unset. `db.NewStore` (`internal/db/store.go` ~102)
  resolves the dialect from `db.Driver()` (`*stdlib.Driver` = PostgreSQL); the probe methods `isPostgres` /
  `postgresDialect` are unexported.
- `.github/workflows/build.yml` job `test` (required) has a postgres service and `TEST_DATABASE_URL`, runs
  `go test -race -timeout 20m ./...` without `-v`, and a step `postgres-backed tests must not skip` that only
  covers `./internal/db/ ./internal/oauth/ -run 'Postgres|TestOpenPool'`. A skipped `postgres` subtest under
  `internal/pa` is green today.

Deployed state checked:

- `$MCTL_GITOPS_ROOT`/`/workdir/mctl-gitops/platform-gitops/services/labs/mctl-telegram/values.yaml` and
  `.../labs/mctl-telegram-preview/values.yaml`: grep for `PA_TRACING_ENABLED`, `PA_TRACE_SAMPLE_RATIO`, `OTEL`
  returned no match, so neither sets the tracing switch read in `cmd/server` (`PA_TRACING_ENABLED`). Tracing is
  therefore not enabled by gitops config in either environment; this slice does not change that.
- mctl MCP tools were not called; the change is test and CI only plus two span-status lines, and touches no
  deployed configuration.

## Proposed solution

### 1. Production fixes (two lines of logic)

- `internal/pa/runloop.go` `AdmitToolCall`: pass `res == ResultDenied` as `errored` instead of `false`. `fenced`
  stays not Error. No other call site of `spans.step` changes.
- `internal/agentworker/paspans.go` `spanStage`: `if result != PAResultOK && result != PAResultApprovalPending {
  sp.SetStatus(codes.Error, "") }`. This mirrors `toolDone`. Metrics (`observeStage` -> `ObservePAWorkerStage`)
  are untouched.

### 2. Dialect-parameterised rigs

- Every rig and harness gets its own fresh store of the leg's dialect, including each inner `t.Run` case; no two
  cases share a store. In `pa_test`, `forEachDialect` is still the only first level, and inner cases obtain a new
  store through a helper chosen by the leg's dialect (`sqliteStore` or `postgresStore`), which asserts that
  dialect. The expected dialect comes from the leg, not from probing the store: the existing `sameDialect` falls
  back to SQLite when its probe fails, so it is not used without that assertion. In `pa`, inner cases call
  `store(t)`. `onDialects` fails a leg whose probe returns without having obtained a store from the factory. No
  converted test calls `newRunLoopHarness` or `newStore` inside a leg. Never `newPostgresTestStore`, the default
  schema, or the `internal/pa/connection` and `internal/pa/linking` helpers.
- `spans_test.go`: change `newSpanRig(t, ratio, m)` to `newSpanRig(t, store *db.Store, ratio, m)`; each of the six
  tests wraps its body in `forEachDialect(t, func(t, s) { ... })`, so names become `TestSpans_X/sqlite/...` and
  `TestSpans_X/postgres/...` with the dialect as first level. `TestSpans_NoToolAndUnsampled` and
  `ToolDispatchResultIsTheCall` keep their inner `t.Run` cases under the dialect level, each on its own new store.
- `trace_test.go`: each of the six tests wraps in `onDialects(t, func(t, store) { h := newRunLoopHarnessOn(t,
  store(t), opts...) })`. `DeliveryReadOnlyWhenEnabled` keeps its `withStore(traceReadSpy{Store: s})` wrapper over
  the dialect store. `ControlBehaviourUnchanged` compares runs within the same dialect.
- Dialect assertion: add one test helper per package, `requireDialect(t, s *db.Store, want string)`, that checks
  `s.DB.Driver()` type (`*stdlib.Driver` vs `*sqlite.Driver`) and, for postgres, `SELECT version()` starts with
  `PostgreSQL`. Both factory paths call it for every store they hand out, on both legs: `forEachDialect` and the
  inner-case helper in `pa_test`, and the factory `onDialects` passes to the probe in `pa`. Red (CI-2), shown for
  both `forEachDialect` and `onDialects`: wire the postgres leg to the SQLite store - the assertion fails.
- Common span rules: add `AssertRunShape(t, spans, terminalJobs)` in a package `pa` `_test.go` file, so that both
  `spans_test.go` (`pa_test`) and `trace_test.go` (`pa`) can call it (one trace id per job; unique span ids;
  `pa.job` has no parent; every other span's parent equals the designed one for its name (`pa.mcp.call` under
  `pa.tool.dispatch`; `pa.update`, `pa.queue`, `pa.attempt`, `pa.delivery` under `pa.job`; the remaining steps
  and worker spans under their `pa.attempt`) and that parent is among the recorded spans, with no exception for
  remote parents; an unknown span name fails; attribute keys within `pa.RunAttrKeys()` plus `mctl.pa.result`;
  exactly one `pa.job` per terminal job). The implementer re-pins the parent table against `spans.go`; a
  difference is a finding. No new attribute keys. Used by V1(a), V1(b), V2, V3 and by every converted case that
  records a whole run. A case whose job does not reach a terminal state in the recorded spans is not a whole run
  (on `main`: `NoToolAndUnsampled` "flag 00" and "empty context", `ToolDispatchResultIsTheCall` "call error",
  `FencedStepParentage`, the cases that run without a recorder or record nothing, and V1(c)); the implementer
  re-pins this list and names each exclusion in a test comment. No case that ends its job (V1(a), V1(b), V2, V3) is ever excluded.

### 3. New tests (`internal/pa/spans_test.go`, all under `forEachDialect`, one fresh store per case)

`TestSpans_DeniedTool` (a), (b) and both `TestSpans_TurnTimeout` cases drive the real `PAWorker.Loop`, so that the
worker itself reports the failure (`reportAbandoned` is called by `Loop`, not by `Run`); a test never posts the
failure reason by hand. Without that report the job stays running and no `pa.attempt` or `pa.job` is recorded.
Synchronisation: the rig's HTTP handler signals a buffered channel after `mux.ServeHTTP` returns for the failure
report on `agentworker.PARouteReply`; the test waits on it (with a failure timeout), cancels the loop, waits for
`Loop` to return, then calls `WaitDeliveries`. No polling with sleeps.

- `TestSpans_DeniedTool`:
  - (a) After the claim set `e.conns.fail.Store(true)` (for example in the model fake's first call), so
    `failingConns.List` returns `connection.ErrUnreadable` and `Dispatcher.resolveConnection` refuses the admitted
    call while resolving its connection. Assert one `pa.tool.dispatch` result `denied` status Error, zero
    `pa.mcp.call`, zero downstream calls on the fake, worker `pa.worker.tool_call` result `denied`.
  - (b) From the model fake's first call (after the claim, before the tool call) raise the stored count to the cap
    via `e.store.DB.Exec("UPDATE pa_jobs SET tool_calls = $1 WHERE principal = $2", cap, alice)`, where `cap` is
    the harness's `MaxToolCalls` (`jobs.DefaultLimits()` on `main`), and check one row changed. The model then asks for a tool. Same assertions.
  - (c) With a claimed job's token, send the connector tool route (`agentworker.PARouteTool`) a request directly
    (not through the model or `PAWorker`, which answers an unknown tool locally) for a pinned `tg` read tool that
    is absent from `SetTools` (for example `tg/search_messages`). Assert the response is the tool-not-in-set
    refusal (403, `connector.ReasonToolNotInSet`), that the claim recorded its `pa.queue` span (so the job is
    sampled), and that no `pa.tool.dispatch` span was recorded.
- `TestSpans_ApprovalPending`: reuse the approval environment (`approval_cards_test.go`; `newDispatchEnv` alone
  has no `Cards`). As on `main` it cannot record this trace: `newWriteEnv`/`newCardEnv` take no harness option,
  claim Alice's run themselves, and `writeWorker` builds the claim by hand without `trace_parent`. In test code
  only, let these helpers pass the tracer option through and keep the server's claim response
  (`DispatchHarness.ClaimRaw`); build the worker's claim from it, replacing only the tool set and tool list with
  the write tool. Build the rig on that environment after `newCardEnv` has run, because `reconfigure` replaces
  `e.d`: mount that dispatcher on the rig mux. Existing callers behave as before. The model asks for the write and
  then answers, so the job ends replied. Assert one `pa.tool.dispatch` result `approval_pending` with status not
  Error (the test pin admits the write as `tg/get_messages`), zero downstream calls, exactly one pending approval
  row, worker `pa.worker.tool_call` result `approval_pending`, status not Error.
- `TestSpans_TurnTimeout`:
  - Turn case: the rig's handler answers 503 on `agentworker.PARouteTurn`. `PAWorker.Now` is offset so that the
    run's remaining time (lease minus the 20 s margin) is under the first 1 s retry backoff and long enough for one
    `/turn` round trip under `-race` (for example 800 ms). A deadline that falls inside a `/turn` request gives
    reason `deadline` and the test fails; it is not retried. Assert no `pa.worker.model_call` span, one
    `pa.attempt`, one `pa.job` with outcome `failed` and reason `turn_timeout`.
  - Model case: a model fake returning `context.DeadlineExceeded` immediately; assert a `pa.worker.model_call`
    span with result `timeout`.

### 4. CI guard

- `scripts/pa-test-guard/main.go` (package `main`, root module, stdlib only): `go run ./scripts/pa-test-guard
  -list scripts/pa-test-guard/required.txt < go-test.json`. It parses `go test -json` events line by line and fails
  on: any line that is not a JSON event with a known `Action` (the set of `go doc test2json` for the pinned Go,
  plus its `attr`, `artifacts`, `build-output` and `build-fail` actions); any `skip` event that has a non-empty
  `Test` (a package-level `skip` without `Test` is accepted only for a package that no list entry names:
  `cmd/ci-anchor`, `cmd/glovo-mcp` and `cmd/glovo-mcp-fakeapi` have no test files and report one); any `fail`
  event, with or without `Test`, and any `build-fail`; any package with a `start` event and no final `pass`,
  `fail` or `skip` package event; a listed package without a final package `pass`; empty input; a list file that
  cannot be read, has no entries, or has any line that is not exactly `package TestName store|plain` (blank lines
  excepted; a bad line is never ignored) or a duplicate entry; a missing required pass. For `store` entries it
  requires `pass` of `<name>/sqlite` and `<name>/postgres` in that package; for `plain` a `pass` of `<name>`. It
  prints `PASS|FAIL|MISSING <package> <test>` per entry and subtest. The guard test also fails if `build.yml`
  cannot be read or the guarded step and its `-run` filter are not found in it.
- `scripts/pa-test-guard/required.txt`: one `package TestName store|plain` per line with the full import path
  (`github.com/mctlhq/mctl-telegram/internal/pa`, which `go test -json` reports for both `pa` and `pa_test`
  files). A1 entries: the 12 converted tests and V1, V2, V3, all `store`.
- `scripts/pa-test-guard/main_test.go`: table tests over synthetic `test2json` streams for the eight cases the
  issue lists, plus a package-level skip of an unlisted package with no test files (accepted), a malformed list line
  and an unknown list kind (rejected). Each bad input is built so that only the check under test rejects it, and the
  test asserts the reason. Runs under the existing `go test -race ./...`.
- `.github/workflows/build.yml`, inside job `test`, after the existing `go test -race` step: step `pa tracing
  tests must pass on both dialects` with `set -euo pipefail`, `go test -count=1 -json -timeout 20m -run
  '<anchored alternation of listed names>' ./internal/pa/... ./internal/db/ ./internal/agentworker/ ./cmd/... |
  go run ./scripts/pa-test-guard -list scripts/pa-test-guard/required.txt`. The `-run` pattern is generated from
  the list or kept in sync by a guard-test check that every list name matches the pattern. The step has no `if:`
  and no `continue-on-error`, and the existing `postgres-backed tests must not skip` and `go test -race` steps are
  unchanged.

## Alternatives

- Fix the guard by adding `-v` and grepping, like the existing `postgres-backed tests must not skip` step.
  Dropped: grep cannot tell package from package for the same test name, cannot detect truncation, and the issue
  requires per-package, per-subtest results.
- A new CI job for the guard. Dropped: only the `test` job is a required check; the issue requires the step inside
  it.
- Fix V2 on the server (mark `approval_pending` as Error). Dropped: the owner decided the worker side changes.
- Make the PostgreSQL helpers `t.Fatal` instead of `t.Skip`. Dropped: changes behaviour for every other caller
  and local development; the guard catches the skip in CI instead.

## Platform impact

- No migrations, no schema change, no new span names, attributes or metrics. The two production changes only
  alter the OTel status of spans that are recorded only when tracing is enabled, which it is not in any deployed
  environment (see Deployed state checked).
- CI time: the new step re-runs the listed tests without `-race` against both dialects; expected a few minutes
  within the 20m bound. The 12 converted tests also double in the main `-race` step.
- Risk, expected to materialise: after conversion `TestSpans_FailedRun` runs twice in one process (`/sqlite` and
  `/postgres`) inside the required `go test -race ./...` step. The race on `main` reproduces in that shape (review
  of 2026-12-01: 12 of 40 processes, SQLite, darwin/arm64) and also in single invocations; its frequency on the
  linux CI runner is unknown. Before converting, the implementer reproduces it on `main` with a compiled `-race`
  test binary and establishes the root cause. If the cause is in test code (including `export_test.go` or the span
  rig), it is fixed there by real synchronisation, in its own commit, with the failure count before and after over
  the same number of runs (at least 40) in the same shape. No assertion is removed or relaxed, and no skip, retry,
  sleep or race-detector exclusion is added. If the cause is in production code, or is not established, the
  implementer changes no production code for it, reports it as a finding with the race report, and says in the
  final commit message that the pull request is not mergeable until the owner decides. A red `test` job from this
  race is never re-run until green. The new tests that drive `PAWorker.Loop`
  use the same failure-report path as this test (an inference, not verified), so they are repeated too (task 9).
- Risk: a `postgres` leg flaking on CI turns the required job red. Bounds are amended only on observed flakiness.
- Every merge to `main` deploys preview; merge only on the owner's explicit GO, given after the operator agent's
  PostgreSQL mutation record (requirements.md "Merge and delivery conditions"). The label `merge:owner-go` alone is
  not the GO.

## Open questions

- See requirements.md: guard location/language, A1 list contents limited to `internal/pa`, and the V1(b) cap via
  raw SQL vs a harness helper.
