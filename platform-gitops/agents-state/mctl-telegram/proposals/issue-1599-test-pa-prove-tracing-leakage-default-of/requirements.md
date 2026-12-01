# test(pa): prove tracing leakage, default-off and control (slice A)

## Context

Issue #1599 is slice A of four (A, B1, B2, C) of the PA tracing verification tracked in #1597 (Refs #1582, #1566).
It adds tests for criteria V1-V8 and V15. They prove that PA tracing does not leak identifiers to downstream
parties, is off by default, does not block the run loop when the collector misbehaves, and does not change control
or accounting behaviour. Production changes are limited to two span-status fixes (V1(b), V2), small wiring
helpers (V6), a shared exporter constructor in `internal/telemetry` (V4, V7), and CI enforcement in
`.github/workflows/build.yml` with one guard script. Tracing stays off in every deployed environment.

This matters for two reasons. The golden control table (V7) is the before/after guard for slices B1 and B2. And
the CI guard closes a gap: today a skipped `postgres` subtest passes silently, because `build.yml` runs `go test`
without `-v` and its skip guard covers only `internal/db` and `internal/oauth`.

## User stories

- AS the platform owner I WANT proof that enabling PA tracing leaks no trace id, span id, job id or free-form
  value to the MCP server, model provider, Bot API or worker-called routes SO THAT a later pilot cannot expose
  private data.
- AS the platform owner I WANT proof that tracing is off unless explicitly configured, and that an unreachable
  collector never slows or changes a run SO THAT enabling it later is a safe, reversible decision.
- AS the implementer of slices B1/B2 I WANT a literal golden table of control outcomes under no tracer, a
  recording tracer and a dropping provider SO THAT any behaviour change is caught.
- AS a reviewer I WANT CI to fail on any skipped or missing required `postgres` subtest SO THAT "green" means
  PostgreSQL was really exercised.

## Acceptance criteria (EARS)

Production fixes
- WHEN `RunLoop.AdmitToolCall` (`internal/pa/runloop.go`) records a store refusal with result `denied`, THE SYSTEM
  SHALL set the `pa.tool.dispatch` span status to Error.
- WHEN `RunLoop.AdmitToolCall` records result `fenced`, THE SYSTEM SHALL keep the status as today (not Error).
- WHEN the agent worker (`internal/agentworker/paspans.go`, `spanStage`) records result `approval_pending`, THE
  SYSTEM SHALL NOT set status Error. Every other result except `ok` SHALL still set Error.

V1 `TestSpans_DeniedTool`
- WHEN a tool call is admitted and then refused while its connection is resolved, or is refused by the store at
  admission (tool-call cap reached by raising the stored count after the claim), THE SYSTEM SHALL record exactly
  one `pa.tool.dispatch` with result `denied` and status Error, no `pa.mcp.call`, no downstream call, and a worker
  span with result `denied`.
- IF a tool is outside the signed tool set, THEN THE SYSTEM SHALL refuse it before the store and record no
  `pa.tool.dispatch`.

V2 `TestSpans_ApprovalPending`
- WHEN a tool call needs approval, THE SYSTEM SHALL record one `pa.tool.dispatch` with result `approval_pending`,
  not Error, with no downstream call and one pending approval. The worker span SHALL have the same result and
  SHALL NOT be Error.

V3 `TestSpans_TurnTimeout`
- WHILE `/turn` is unavailable until the run deadline, THE SYSTEM SHALL record no model span, one `pa.attempt`
  and one `pa.job` with outcome `failed`, reason `turn_timeout`.
- WHEN the model deadline passes, THE SYSTEM SHALL record a worker model span with result `timeout`.

V15 `TestSpans_NoLeakage`
- WHILE draft streaming is on and tracing records, THE SYSTEM SHALL send no `traceparent`, `tracestate` or
  `baggage` header to the downstream MCP server, the model provider, the Bot API or any worker-called server
  route. No header or (decoded) body SHALL contain the test trace id, a span id or the job id, except the wire
  exceptions listed per route and per field in the test: the job id in the signed pa-job token, and the Bot API
  draft call's `draft_id` (`draftID` in `internal/pa/typing.go`).
- WHEN spans are exported over OTLP, THE SYSTEM SHALL emit only attribute keys in `RunAttrKeys()`, exactly the
  allowed resource attributes, values only from closed sets / numeric job id or attempt / booleans, no fixture
  text, principal id, chat id or token, no span events or links, and empty status descriptions.

V4 `TestSpans_BlackholeCollectorRunLoopUnchanged`
- WHILE the collector accepts connections and never answers (queue 4, batch 2), THE SYSTEM SHALL finish claim,
  reply and delivery each within 250 ms of an in-test tracing-off baseline, with outcomes and rows equal to the
  tracing-off run, and a drop counter equal to the number of spans not exported.
- IF the collector answers 503, THEN THE SYSTEM SHALL count the batch as dropped.
- THE test SHALL build its exporter through the same `internal/telemetry` constructor that `Setup` uses. Only
  queue, batch, interval and timeout may differ.

V5 `TestSpans_SetupFailureAndBadContextUnchanged`
- IF the endpoint is invalid, THEN THE SYSTEM SHALL return a no-op provider and log one fixed warning.
- IF a run-loop run has an unparsable stored trace context, THEN THE SYSTEM SHALL record no spans from the claim
  on and SHALL leave outcomes unchanged.

V6 `TestPATracer_DisabledIsNil`, `TestPAE2E_TracingOffOpensNoConnection`
- WHILE the flag is unset, `false`, `true` with an empty endpoint, or `OTEL_SDK_DISABLED=true`, THE SYSTEM SHALL
  give the server and agent-worker wiring a nil tracer. A full claim, turn, reply and delivery SHALL open no
  connection and SHALL NOT read the stored context for a span.
- WHEN shutdown runs against the blackhole collector, THE SYSTEM SHALL return within its deadline.
- THE tests SHALL go red when `cmd/server/main.go` or `cmd/agent-worker/main.go` stop obtaining the tracer
  through the tested wiring helper.

V7 `TestSpans_GoldenControlTable`
- THE listed control cases SHALL be: claim, turn, tool, reply and draft with every refusal and release mode;
  `/new`; `/forget`; consent withdrawal; replacement of a queued job by a new conversation; lease expiry;
  claim-time cancellation (conversation expired, principal not allowed, principal disabled); claim-failure
  cancellation (deterministic and at the cap); quiet release (a newer job queued); cancellation found by the draft
  route, by the draft refresh check and by tool-result recording; `/new`, `/forget` and consent withdrawal while a
  tool call is in flight (dispatcher response and the recorded call result); and a stale turn, tool call and reply
  on a run loop that did not claim.
- WHEN each listed control case runs with no tracer, a recording tracer and a dropping provider, THE SYSTEM SHALL
  produce identical literal expected values for: HTTP status, stop label, job state and release mode, failure
  reason, `pa_usage` rows (held and settled), settled amount, approvals, outbox kinds, owed notices, admin alerts,
  the PA job failure metric and the #1446 metric deltas.
- THE claim-failure rows SHALL record today's behaviour, with a comment that this is the defect of #1596 and not an
  approved value.

V8
- WHILE `MCTL_TEST_PA_TRACER=record` is set, THE SYSTEM SHALL run the `internal/pa/...`, `internal/db` and
  `internal/agentworker` suites with a recording tracer and a `TracingConfig` sampling ratio of 1.
- THE switch SHALL replace only a harness default. A test that chooses its tracer, including a deliberate nil
  tracer (tracing-off cases, the golden no-tracer mode, `TestSpans_DeliveryReadOnlyWhenEnabled/*/off`), SHALL keep
  its choice in record mode.
- IF the switch is on and a demonstration test in a wired package recorded no span, THEN that test SHALL fail.
- THE twelve existing `TestSpans_*` tests in `spans_test.go` and `trace_test.go` named in the issue SHALL run as
  `sqlite` and `postgres` subtests.

Mutations (each SHALL be shown red, then green with it reverted)
- V1: (a) the dispatcher's initial result changed from `denied` to `ok`; (b) the V1(b) fix reverted.
- V2: the result changed to `ok`; the worker fix reverted.
- V3: the failure reason dropped; `timeout` removed from the worker's result set.
- V4: a blocking export on the request path. V5: the claim refused on a parse failure.
- V6, for each binary: the `Enabled()` guard removed; `main` bypassing the helper.
- V7, under tracing only: a changed release mode; a changed refusal stop label.
- V8, per wired package: switch on, recorder not wired.
- V15, each separately: the trace id added to one outbound body; a `traceparent` header added to one request; a
  free-form attribute value.
- Dialect: the postgres leg wired to the SQLite store. Guard: each synthetic bad input accepted.

Common rules
- THE tests SHALL check, for every whole recorded run: one trace per job, unique span ids, parents as designed and
  present among the recorded spans, only allowlisted attributes, and exactly one `pa.job` per terminal job.
- EVERY store test SHALL run as `TestX/sqlite` and `TestX/postgres`. The postgres leg SHALL obtain a fresh schema
  from an approved helper (`onDialects` / `newPostgresStore` or `forEachDialect` in `internal/pa`, `forEachPAStore`
  in `cmd/server`, `emptyPostgresSchema` + `MigrateCached` in `internal/db`) and SHALL assert the server dialect. It
  SHALL NOT use `newPostgresTestStore`, the default schema, or the same-named helpers of `internal/pa/connection`
  and `internal/pa/linking`.
- No new `t.Skip`, synthetic fixtures only, no sleeps used as synchronisation.

CI enforcement
- WHEN the required `test` job runs, THE SYSTEM SHALL run the listed tests with `go test -count=1 -json` and pipe
  the output, with `set -o pipefail`, to a guard. The guard SHALL fail on any of these:
  - an empty or unreadable required list;
  - any `skip` result of a test or subtest (a package-level event without a test name, such as the `skip` that
    `go test -json` emits for a package with no test files, is not a failure);
  - a store test without both `/sqlite` and `/postgres` passes in its package;
  - a plain test without a pass in its package;
  - any `fail`, including a build failure;
  - truncated or unparsable output;
  - a non-zero `go test` exit.
- A package with no matching test SHALL NOT by itself be a failure; the required list is what prevents an empty
  run.
- THE guard SHALL print one result line per required entry and subtest.
- THE record-mode step SHALL fail on any `fail` result, truncated output or non-zero `go test` exit, SHALL NOT
  fail on skips (those suites contain opt-in and SQLite-only skips), and SHALL take its demonstration tests from a
  checked-in list of its own, `package TestName plain`, one entry per wired package; an empty list or an absent
  entry SHALL fail.
- THE `test` job SHALL also run `TestSpans_BlackholeCollectorRunLoopUnchanged` with `-race -count=20`, and the V8
  record-mode step, which requires a logged non-zero span count from each demonstration test of a wired package.
- A Go test of the guard SHALL reject each synthetic bad input listed in the issue and SHALL accept the good input.

## Out of scope

- V0, V9-V14, V16, V17; terminal-path span ownership; #1596; enabling tracing, deploy configuration, pilot runs,
  live provider calls.
- New span names, attribute keys or metrics; any change to authorization, consent, budget, lease, fencing or
  accounting behaviour.
- Any production change other than the four listed in the issue. Other failing criteria are reported as findings.
- Closing #1597, #1582 or #1566 (referenced with `Refs` only). Splitting into more than one pull request.
- Proving PostgreSQL in the implementer environment. CI and the named operator agent run do that.

## Open questions

- Approval gate preconditions (the `merge:owner-go` label, an observed merge hold, the #1597 proposal `rejected`)
  are outside what this run can observe. The approver must check them before approving.
- Name and location of the guard script and of the required-tests list are not fixed by the issue. This proposal
  uses `scripts/pa-test-guard/` (Go `main` plus `_test.go`) and `scripts/pa-test-guard/required.txt`.
- V8 demonstration tests: `internal/db` takes no tracer today and is only named as such. It is unclear whether
  `cmd/server` counts as a "wired package" for the record step. This proposal treats it as out of the V8 trees,
  which the issue lists as three.
- The 250 ms bound in V4 is fixed. If CI shows flakiness, it needs an approved amendment, not an implementer
  change.
