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

- `spans_test.go`: change `newSpanRig(t, ratio, m)` to `newSpanRig(t, store *db.Store, ratio, m)`; each of the six
  tests wraps its body in `forEachDialect(t, func(t, s) { ... })`, so names become `TestSpans_X/sqlite/...` and
  `TestSpans_X/postgres/...` with the dialect as first level. `TestSpans_NoToolAndUnsampled` and
  `ToolDispatchResultIsTheCall` keep their inner `t.Run` cases under the dialect level.
- `trace_test.go`: each of the six tests wraps in `onDialects(t, func(t, store) { h := newRunLoopHarnessOn(t,
  store(t), opts...) })`. `DeliveryReadOnlyWhenEnabled` keeps its `withStore(traceReadSpy{Store: s})` wrapper over
  the dialect store. `ControlBehaviourUnchanged` compares runs within the same dialect.
- Dialect assertion: add one test helper per package, `requireDialect(t, s *db.Store, want string)`, that checks
  `s.DB.Driver()` type (`*stdlib.Driver` vs `*sqlite.Driver`) and, for postgres, `SELECT version()` starts with
  `PostgreSQL`. `forEachDialect` and `onDialects` call it on their `postgres` leg (and `sqlite` on theirs), so
  every listed store test asserts the server dialect. Red: wire the postgres leg to `sqliteStore` - the
  assertion fails.
- Common span rules: add `assertRunShape(t, spans, terminalJobs)` in `spans_test.go` (one trace id per job, unique
  span ids, every `Parent.SpanID` present among recorded spans or the designed remote parent, attribute keys
  within the allowlist already used by existing tests, exactly one `pa.job` per terminal job). Used by V1, V2, V3
  and the converted whole-run tests. The allowlist is taken from the existing tests/`runAttrs` keys; no new keys.

### 3. New tests (`internal/pa/spans_test.go`, all under `forEachDialect`)

- `TestSpans_DeniedTool`:
  - (a) A tool in the signed set whose connector dispatch refuses after admission with the connection resolved
    (a dispatch refusal path in `connector/dispatch.go` that leaves `toolResult` at `pa.ResultDenied`, e.g. a
    connector-level deny with a resolved connection, using the dispatcher fakes already in
    `dispatch_acceptance_test.go`). Assert one `pa.tool.dispatch` result `denied` status Error, zero
    `pa.mcp.call`, zero downstream calls on the fake, worker `pa.worker.tool_call` result `denied`.
  - (b) After `Claim`, raise `pa_jobs.tool_calls` to the cap via `e.store.DB.Exec("UPDATE pa_jobs SET tool_calls
    = $1 WHERE id = $2", cap, job)`, then let the worker call a tool. Same assertions.
  - (c) The model requests a tool name not in the signed set: assert zero `pa.tool.dispatch`.
- `TestSpans_ApprovalPending`: an approve-gated tool from the existing approval fixtures. Assert one
  `pa.tool.dispatch` result `approval_pending` with status not Error, zero downstream calls, exactly one pending
  approval row (existing harness read), worker `pa.worker.tool_call` result `approval_pending`, status not Error.
- `TestSpans_TurnTimeout`:
  - Turn case: the rig's mux answers 503 on `agentworker.PARouteTurn` until the worker's run deadline (deterministic
    via the rig's injected `Now`/deadline, no sleeps). Assert no `pa.worker.model_call` span, one `pa.attempt`, one
    `pa.job` with outcome `failed` and reason `turn_timeout`.
  - Model case: a model fake returning `context.DeadlineExceeded` immediately; assert a `pa.worker.model_call`
    span with result `timeout`.

### 4. CI guard

- `scripts/pa-test-guard/main.go` (package `main`, root module, stdlib only): `go run ./scripts/pa-test-guard
  -list scripts/pa-test-guard/required.txt < go-test.json`. It parses `test2json` events line by line
  (`Action`, `Package`, `Test`), fails on any parse error or missing final package event (truncation), any
  `skip`, any `fail`, a build failure (`build-output`/`build-fail` or package-level `fail` without tests), an
  empty or unreadable list, or a missing required pass. For `store` entries it requires `pass` of
  `<name>/sqlite` and `<name>/postgres` in that package; for `plain` a `pass` of `<name>`. It prints
  `PASS|FAIL|MISSING <package> <test>` per entry and subtest.
- `scripts/pa-test-guard/required.txt`: one `package TestName store|plain` per line with the full import path
  (`github.com/mctlhq/mctl-telegram/internal/pa`, which `go test -json` reports for both `pa` and `pa_test`
  files). A1 entries: the 12 converted tests and V1, V2, V3, all `store`.
- `scripts/pa-test-guard/main_test.go`: table tests over synthetic `test2json` streams for the eight cases the
  issue lists; runs under the existing `go test -race ./...`.
- `.github/workflows/build.yml`, inside job `test`, after the existing `go test -race` step: step `pa tracing
  tests must pass on both dialects` with `set -euo pipefail`, `go test -count=1 -json -timeout 20m -run
  '<anchored alternation of listed names>' ./internal/pa/... ./internal/db/ ./internal/agentworker/ ./cmd/... |
  go run ./scripts/pa-test-guard -list scripts/pa-test-guard/required.txt`. The `-run` pattern is generated from
  the list or kept in sync by a guard-test check that every list name matches the pattern.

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
- Risk: the known `TestSpans_FailedRun` race under `-race -count>1` (seen on `main`) may surface more often with
  the doubled run; it is reported as a finding, compared against `main`, and the test is not weakened.
- Risk: a `postgres` leg flaking on CI turns the required job red. Bounds are amended only on observed flakiness.
- Every merge to `main` deploys preview; merge only on the owner's `merge:owner-go` after the operator agent's
  PostgreSQL mutation record.

## Open questions

- See requirements.md: guard location/language, A1 list contents limited to `internal/pa`, and the V1(b) cap via
  raw SQL vs a harness helper.
- V1(a) needs a dispatcher refusal path that occurs after admission with the connection resolved and before any
  downstream call; the implementer must pick the concrete path in `connector/dispatch.go` (around line 459 onward)
  and name it in the test comment.
