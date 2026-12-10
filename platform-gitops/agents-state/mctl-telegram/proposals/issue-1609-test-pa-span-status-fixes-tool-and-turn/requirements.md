# PA tracing slice A1: span-status fixes, denied/approval/turn-timeout span tests, dialect conversion and CI no-skip guard

## Context

Issue mctlhq/mctl-telegram#1609 is slice A1 of the PA tracing verification tracked in #1597 (it refs #1582 and
#1566). The owner split slice A (#1599) into A1, A2 and A3 on 2026-12-01. A1 covers acceptance items V1, V2 and V3,
converts the twelve existing `TestSpans_*` tests to run against both SQLite and PostgreSQL, and adds a CI guard
inside the required `test` job of `.github/workflows/build.yml`. A2 depends on this slice.

Two span-status defects are in scope and are the only production code changes. (1) `RunLoop.AdmitToolCall`
(`internal/pa/runloop.go`, around line 1349-1353 on `main` `e8dd948`) records a store refusal at admission as
`pa.tool.dispatch` result `denied` but passes `errored=false`, so the span is not marked Error. (2) The worker's
`spanStage` (`internal/agentworker/paspans.go`, around line 93) marks every result other than `ok` as Error,
including `approval_pending`, while the server's `toolDone` (`internal/pa/spans.go`, line 409) treats
`approval_pending` as not Error. Today a skipped `postgres` subtest is green in CI, because the PostgreSQL helpers
skip when the server is unreachable and the existing skip guard only covers `internal/db` and `internal/oauth`. This
slice closes that gap for the listed tests. Tracing stays off in every deployed environment.

## User stories

- AS the platform owner I WANT a denied tool call and a pending approval to carry the correct span status on both
  the server and the worker SO THAT a trace never shows a policy outcome as a failure, or a failure as a success.
- AS a reviewer of the PA tracing work I WANT each listed span test to pass against SQLite and PostgreSQL, and CI
  to fail when a listed test or subtest is skipped, missing or failing, SO THAT a PostgreSQL-only regression cannot
  merge green.
- AS the operator agent that runs the PostgreSQL mutations before merge I WANT one result line per required test
  and subtest in the job log SO THAT I can cite the guard's `PASS` lines on the pull request.

## Acceptance criteria (EARS)

Production behaviour (the only production changes):

- WHEN the store refuses a tool call at admission (`AdmitPAToolCall` returns an error that is not stale) THE
  SYSTEM SHALL record one `pa.tool.dispatch` span with result `denied` and status Error.
- WHEN the store refuses a tool call at admission because the row is stale (`isStale(err)`) THE SYSTEM SHALL record
  `pa.tool.dispatch` with result `fenced` and the same status as today (not Error).
- WHEN the worker records a stage span with result `approval_pending` THE SYSTEM SHALL leave the span status unset
  (not Error).
- WHEN the worker records a stage span with any result other than `ok` or `approval_pending` THE SYSTEM SHALL set
  status Error, as today.
- WHILE this slice is applied THE SYSTEM SHALL keep every outcome label, failure reason, metric, admin alert,
  span name and attribute key unchanged.

V1 `TestSpans_DeniedTool` (package `internal/pa`, file `spans_test.go`):

- WHEN a tool call is admitted and then refused by the connector dispatcher while its connection is resolved THE
  SYSTEM SHALL record exactly one `pa.tool.dispatch` with result `denied`, status Error, no `pa.mcp.call`, no
  downstream call, and a worker `pa.worker.tool_call` span with result `denied`.
- WHEN a tool call is refused by the store at admission because the stored tool-call count was raised to the cap
  after the claim THE SYSTEM SHALL record exactly one `pa.tool.dispatch` with result `denied`, status Error, no
  `pa.mcp.call`, no downstream call, and a worker span with result `denied`.
- IF the server receives a tool call, under a claimed job's token, for a tool outside the job's signed tool set
  THEN THE SYSTEM SHALL refuse it before the store and record no `pa.tool.dispatch` span.
- IF the dispatcher's initial `toolResult` is changed from `pa.ResultDenied` to `ok` THEN case (a) SHALL fail; IF
  the `AdmitToolCall` fix is reverted THEN case (b) SHALL fail.

V2 `TestSpans_ApprovalPending`:

- WHEN a tool that needs approval is called THE SYSTEM SHALL record one `pa.tool.dispatch` with result
  `approval_pending` and status not Error, no downstream call, exactly one pending approval, and a worker
  `pa.worker.tool_call` span with result `approval_pending` and status not Error.
- IF the server result is changed to `ok`, or the worker fix is reverted, THEN the test SHALL fail.

V3 `TestSpans_TurnTimeout`:

- WHEN `/turn` answers unavailable (503) until the run deadline THE SYSTEM SHALL record no model span, exactly one
  `pa.attempt` and exactly one `pa.job` with outcome `failed` and reason `turn_timeout`.
- WHEN the model call reaches its deadline THE SYSTEM SHALL record a worker model span with result `timeout`.
- IF the reason is dropped, or `timeout` is removed from the worker's `paSpanResults`, THEN the test SHALL fail.

Common span rules (asserted by V1, V2, V3 and by any converted test that records a whole run):

- WHILE recording a whole run THE SYSTEM SHALL produce one trace per job, unique span ids, every parent as designed
  and present among the recorded spans, only allowlisted attributes, and exactly one `pa.job` per terminal job.

V8 (conversion part):

- WHEN the twelve existing tests (`spans_test.go`: `RunWithToolTree`, `NoToolAndUnsampled`, `FailedRun`,
  `ConcurrentWorkerIsolation`, `ToolDispatchResultIsTheCall`, `WorkerJobContextCarriesNoSpan`; `trace_test.go`:
  `ControlBehaviourUnchanged`, `DeliveryReadOnlyWhenEnabled`, `DeliveryTraceReadBounded`, `LeaseExpiryParentage`,
  `RetryAndFencedParentage`, `FencedStepParentage`, all `TestSpans_*`) run THE SYSTEM SHALL run each as a
  first-level `sqlite` and `postgres` subtest.
- WHILE a `postgres` subtest runs THE SYSTEM SHALL obtain its store from `forEachDialect`/`postgresStore`
  (package `pa_test`) or `onDialects`/`newPostgresStore` (package `pa`) with a fresh schema, and SHALL assert the
  server dialect is PostgreSQL. IF that leg is wired to a SQLite store THEN the test SHALL fail.
- WHILE a listed store test runs THE SYSTEM SHALL give every rig and harness, including each inner `t.Run` case,
  its own fresh store of the leg's dialect. IF a leg completes without having obtained a store from the factory
  THEN the test SHALL fail.

CI guard:

- WHEN the required `test` job runs THE SYSTEM SHALL run `go test -count=1 -json -timeout 20m` over
  `./internal/pa/... ./internal/db/ ./internal/agentworker/ ./cmd/...` with a `-run` filter matching every listed
  name, under `set -o pipefail`, and pipe the output to the guard.
- IF the required list is empty or unreadable, has no entries, or has a malformed or duplicate line; any test or
  subtest reports `skip`; a package that a list entry names reports a package-level `skip` or has no final package
  `pass`; a listed `store` test lacks a `pass` of both `<name>/sqlite` and `<name>/postgres` in its package; a
  listed `plain` test lacks a `pass` in its package; any `fail` (including a build failure) appears; the output is
  empty, truncated or unparsable; or `go test` exits non-zero, THEN THE SYSTEM SHALL fail the step. A
  package-level `skip` without a test name for a package that no list entry names (a package with no test files)
  is not a failure.
- WHEN the guard finishes THE SYSTEM SHALL print one result line per required entry and subtest (result, package,
  test name).
- WHEN ordinary `go test ./...` runs THE SYSTEM SHALL run a Go test of the guard against synthetic outputs (skipped
  subtest, missing postgres pass, empty list, listed test absent, right name in wrong package, build failure,
  truncated output, malformed list line, unknown list kind, all good including a package-level skip of an unlisted
  package with no test files), each bad input rejected for the stated reason.

## Merge and delivery conditions (not implementer tasks except where said)

- Before merge, a named operator agent run SHALL execute the PostgreSQL mutations (red, then green) for V1 (both),
  V2 (both), V3 (both) and CI-2 (the postgres leg wired to SQLite, once through `forEachDialect` and once through
  `onDialects`), and SHALL record on the pull request: those results, the run link, the guard's result lines with
  no skip, proof that the guard step goes red without `TEST_DATABASE_URL`, `Refs` to #1582 and #1566, and the open
  boxes. This record is a condition of the owner's merge GO. The label `merge:owner-go` alone is not the GO.
- The implementer proves red and green on SQLite only and claims nothing about PostgreSQL.
- One pull request. #1597, #1582 and #1566 stay open and are referenced with `Refs` only (implementer: commit
  messages carry no closing keyword for them).
- Every existing required check is kept; no time or cost budget is raised.

## Out of scope

- V0, V4-V7, the rest of V8 (slice A3), V9-V17, slices A2, A3, B1, B2, C.
- #1596 (claim-failure cancellations recorded as `lease_expired`): no outcome label, failure reason, metric or
  admin alert changes.
- Terminal-path span ownership, the `internal/telemetry` constructor, wiring helpers, `-demo` mode, the record-mode
  step and the repeated-run step.
- Enabling tracing, deploy configuration, pilot runs, live provider calls; new span names, attribute keys or
  metrics; any authorization, consent, budget, lease, fencing or accounting change.
- Any production change for the known `TestSpans_FailedRun` data race. It is reproduced, diagnosed and reported;
  only a root cause in test code is fixed, as design.md "Platform impact" says.
  This is an explicit exception, decided by the owner, to the issue's finding-only rule.
- Any change to the existing `postgres-backed tests must not skip` step.

## Open questions

- Guard implementation language and location: the issue says "guard script" with a Go test. This proposal uses a
  Go `package main` at `scripts/pa-test-guard/` (main.go, main_test.go, required.txt) run with `go run`, because the
  root module already covers `scripts/` and the Go test then runs under the existing `go test -race ./...` step.
  A shell script tested from Go would also satisfy the issue.
- Whether `internal/agentworker` and `cmd/...` contain any A1 entry: the worker span assertions live in
  `internal/pa/spans_test.go` (which drives a real `agentworker.PAWorker`), so `required.txt` lists only
  `internal/pa` entries in A1; the other packages are in the `go test` invocation so A2/A3/B/C can extend the list
  without editing the workflow.
- The V1(b) cap is reached by a test-only `UPDATE pa_jobs SET tool_calls = ...` after the claim. If the owner
  prefers a harness helper in `internal/pa/export_test.go`, the effect is the same.
