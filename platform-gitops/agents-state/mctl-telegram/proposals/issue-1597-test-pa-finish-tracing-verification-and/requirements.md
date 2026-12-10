# Finish PA tracing verification (V0-V17) and fix terminal-path span ownership (AC26)

## Context

PA tracing Phase B (#1582, merged default-off in #1584, `be0492f1`) emits retroactive spans from
`internal/pa/spans.go`. AC26 of the approved #1582 proposal says `pa.job` SHALL be ended exactly once, by
the process whose conditional terminal update affected the row, with parents taken only from trusted
state. Issue #1597 shows AC26 fails. Several statements that move a `pa_jobs` row to a terminal status
(`cancelled`, `expired`, `done`) record no `pa.job` at all (E1-E8), one records it without `pa.attempt` (E9),
and the claim-failure cancellation is labelled `lease_expired` (E11). The #1582 test tasks T11, T13, T14 and
T15 and the pilot checks P1-P3 are also incomplete.

This proposal completes the verification checklist V0-V17 of #1597 and fixes the terminal-path ownership
defect. It does so without changing control behaviour (AC19, AC30) and without propagating anything to
external services or worker-called routes (AC20). Tracing stays off: the deployed service has no
`PA_TRACING_ENABLED` / `otel` setting. #1582 and #1566 stay open and are referenced with `Refs` only.

## User stories

- AS the platform owner I WANT every terminal transition of a PA job to produce exactly one `pa.job` from
  the process that ended it SO THAT a trace can be trusted when tracing is enabled later.
- AS a reviewer I WANT each checklist box backed by a named test that runs on SQLite and PostgreSQL, with
  mutation proof SO THAT AC26 and T11-T15 cannot be reported complete while partial.
- AS an on-call engineer I WANT tracing failures (blackhole collector, bad endpoint, bad stored context) to
  leave the run loop's behaviour and latency unchanged SO THAT enabling tracing can never hurt PA users.
- AS a privacy reviewer I WANT proof that no trace, span or job id reaches downstream MCP servers, the
  model provider, the Bot API or worker-called routes SO THAT AC20 holds.

## Acceptance criteria (EARS)

General (apply to every criterion below)
- R0. WHEN a criterion names a test THE delivery SHALL provide that test, and the test SHALL run as both a
  `sqlite` and a `postgres` subtest if it touches a store. PostgreSQL SHALL use a fresh schema per test
  (`onDialects`/`newPostgresStore` in `internal/pa/outbox_probe_test.go`, `forEachDialect` in
  `internal/pa/dispatch_acceptance_test.go`, `forEachPAStore` in `cmd/server`, `emptyPostgresSchema` +
  `MigrateCached` in `internal/db`). The PR SHALL link `-v` output with no `SKIP` on either dialect, and
  record a red run on the stated mutation and a green run with the mutation reverted.
- R0b. WHILE any change of this proposal is present THE SYSTEM SHALL keep HTTP status, stop labels, job
  state, release mode, settlement, notices, delivery, `pa_usage` rows and #1446 metric deltas unchanged,
  with tracing off and on. The only exception is the label change of E11 (R17), which is listed here as
  intended.

Dependency evidence
- V0. WHEN slice S0 is delivered THE delivery SHALL post on #1597 the `go.mod` diff, the new indirect
  modules, and the `cmd/server` and `cmd/agent-worker` binary size deltas between `1afa65c5` and `be0492f1`,
  together with the commands used.

T11, span cases
- V1. WHEN a tool call is (a) admitted and then refused while its connection is resolved, or (b) refused
  by the store at admission (tool-call cap) THE SYSTEM SHALL record one `pa.tool.dispatch` with result
  `denied` and status Error, no `pa.mcp.call`, and no downstream call. The worker span result SHALL be
  `denied`. IF (c) the tool is outside the signed tool set THEN THE SYSTEM SHALL record no
  `pa.tool.dispatch`. Test: `TestSpans_DeniedTool`.
- V2. WHEN a tool call is answered `approval_pending` THE SYSTEM SHALL record one `pa.tool.dispatch` and
  one `pa.worker.tool_call` with result `approval_pending` and status not Error. There SHALL be no
  downstream call and one pending approval. The worker side changes: `internal/agentworker/paspans.go`
  stops marking `approval_pending` as Error. Test: `TestSpans_ApprovalPending`.
- V3. WHEN `/turn` stays unavailable until the run deadline THE SYSTEM SHALL record no model span, one
  `pa.attempt` and one `pa.job` with outcome `failed` and reason `turn_timeout`. WHEN the model call hits
  its deadline THE worker SHALL record a model span with result `timeout`. Test: `TestSpans_TurnTimeout`.

T13, no leakage
- V15. THE SYSTEM SHALL NOT send a `traceparent`, `tracestate` or `baggage` header to downstream MCP
  servers, the model provider, the Bot API or worker-called server routes. No header or body of such a
  request SHALL contain a trace id, span id or job id, except where the wire contract requires it; each
  exception SHALL be listed per route in the test. Every span attribute key SHALL be in `RunAttrKeys()`.
  Every attribute value SHALL be in its closed set, a numeric job id or attempt, or a boolean. Spans SHALL
  have no events, and status descriptions SHALL be empty. Test: `TestSpans_NoLeakage`.

T14, collector failure and default off
- V4. WHILE the collector accepts connections and never answers (queue 4, batch 2) THE SYSTEM SHALL finish
  claim, reply and delivery each within 250 ms of the tracing-off baseline, with outcomes and rows equal
  to the tracing-off run. The drop counter SHALL equal the number of spans not exported. IF the collector
  answers 503 THEN THE SYSTEM SHALL count that batch as dropped. The result SHALL be stable over
  `-race -count=20`. Test: `TestSpans_BlackholeCollectorRunLoopUnchanged`.
- V5. IF the endpoint is invalid THEN `telemetry.Setup` SHALL return a no-op provider and log one fixed
  warning. IF the stored context of a run cannot be parsed THEN THE SYSTEM SHALL record no span from the
  claim on, with outcomes unchanged. Test: `TestSpans_SetupFailureAndBadContextUnchanged`.
- V6. WHILE the tracing flag is unset, `false`, `true` with an empty endpoint, or `OTEL_SDK_DISABLED=true`,
  the server and agent-worker wiring SHALL pass no tracer. A full claim, turn, reply and delivery SHALL then
  open no collector connection and SHALL NOT read the stored context for a span. Shutdown SHALL return
  within its deadline against the blackhole. Tests: `TestPATracer_DisabledIsNil`,
  `TestPAE2E_TracingOffOpensNoConnection`.

T15, unchanged control behaviour
- V7. WHEN the claim, turn, tool, reply and draft golden cases run (every refusal and every release mode
  included) THE SYSTEM SHALL give identical results with no tracer, a recording tracer and a dropping
  provider. Compared: HTTP status, stop label, job state and release mode, failure reason, `pa_usage` rows,
  settled amount, outbox kinds and #1446 metric deltas, each against literal expected values. Test:
  `TestSpans_GoldenControlTable`.
- V8. WHEN the test-only switch selects a recording tracer THE `internal/pa/...` and `internal/agentworker`
  suites SHALL pass and demonstrably record spans; with no tracer they SHALL pass too. `internal/db` takes no
  tracer and is named as such. The existing span tests in `internal/pa/spans_test.go` and
  `internal/pa/trace_test.go` SHALL run as `sqlite` and `postgres` subtests.

Terminal-path ownership (AC26)
- V16. WHEN a statement moves a `pa_jobs` row to `done`, `cancelled` or `expired` and its transaction
  commits THE SYSTEM SHALL record exactly one `pa.job`. It SHALL come from the process that executed that
  statement, after the commit, with the stored root span id and the outcome/reason of the per-path table in
  design.md. WHEN the row was `claimed` at that moment THE SYSTEM SHALL also record exactly one `pa.attempt`
  with the row's attempt number. The attempt SHALL be `partial` when the recording process holds no claim
  state for that attempt.
- V16a. IF the transaction rolls back, or the statement affected no row, THEN THE SYSTEM SHALL record no
  span.
- V16b. WHEN a new statement that sets `pa_jobs.status` is added to `internal/db` without an entry in the
  terminal-writer owner table THE static check `TestPAJobStatusWritersHaveOwners` SHALL fail.
- V16c. Deleting an account's rows (`internal/db/pa_account.go`) and sweeping old terminal rows
  (`SweepPAState`) SHALL NOT be terminal transitions and SHALL record nothing.
- V16 is verified by `TestSpans_TerminalOwnership`. It covers E1-E8 and principal disable, on the claiming
  process and on a process that did not claim, for claimed and queued jobs where both exist.
- V17. WHEN a deterministic claim failure or the claim-failure cap cancels a job while claiming THE SYSTEM
  SHALL record `pa.job` with `failure_reason` `claim_failed`. The outcome SHALL be the one #1596 decides,
  defaulting to `failed`. It SHALL never be `lease_expired`. Test: `TestSpans_ClaimFailureCancellation`.

P1-P3, restart, split replicas, retry and fencing
- V9. WHEN a run loop restarts before a claim THE SYSTEM SHALL record a complete attempt and observation.
  WHEN it restarts after a claim THE SYSTEM SHALL record a partial attempt with start equal to end and
  observation `partial/timer_missing`. Either way there SHALL be one trace, one `pa.job`, and the same
  outcome as without the restart. Tests: `TestSpans_RestartBeforeClaim`, `TestSpans_RestartAfterClaim`.
  The P1 wording of #1582 ("observations are partial") is amended as stated in design.md.
- V10. WHEN a lease expires and a restarted run loop expires it THE SYSTEM SHALL record one `pa.job`
  `lease_expired` and one partial `pa.attempt` with the row's attempt number. Test:
  `TestSpans_RestartThenLeaseExpiry`.
- V11. WHILE two run loops serve one store alternately or concurrently THE SYSTEM SHALL record one
  `pa.job`, from the process whose update ended the job. There SHALL be one terminal observation, no
  duplicate span id and one settlement. Tests: `TestSpans_SplitReplicaAlternating`,
  `TestSpans_SplitReplicaConcurrentReply`.
- V12. WHEN `/new`, `/forget` or consent withdrawal is handled by one process while another holds the claim
  THE SYSTEM SHALL record one `pa.job` `cancelled` from the process that wrote the cancellation, and none
  from the other. Test: `TestSpans_SplitReplicaCancel`.
- V13. WHEN the cross-replica matrix runs (retry after release; claim-failure cap reached through a
  pre-handoff release and, separately, through the claim path; expiry seen twice; concurrent expiry; stale
  turn, tool and reply after the job ended, sent to the claiming process and to another) THE SYSTEM SHALL
  give sibling attempts distinct fixed ids and exactly one `pa.job`. Each row SHALL assert its outcome,
  failure reason and exact step spans; the non-claiming process SHALL record zero spans. Test:
  `TestSpans_CrossReplicaMatrix`.
- V14. WHILE a tool is admitted on one process and its result is handled on another, or a turn, tool or
  reply step is refused on a process that did not claim THE SYSTEM SHALL record no `pa.tool.dispatch`, no
  `pa.mcp.call` and no step span. This is a pinned absence, documented and subject to owner acceptance.
  Test: `TestSpans_NonClaimingStepAbsence`.

## Out of scope

- Enabling tracing anywhere, preview or production configuration, pilot runs, live provider calls, pilot
  precondition P4 / AC23.
- New span names, attribute keys or metrics; any change to the AC26 wording other than the decision-1
  reading recorded here for owner acceptance.
- Changing authorization, consent, budget, lease, fencing or accounting behaviour.
- A durable (crash-safe) span outbox.
- Persisting tool-dispatch start state so a different process could close `pa.tool.dispatch` (E10).
- Closing #1582 or #1566.

## Open questions

- Decision 1 (owner acceptance required): this proposal reads "exactly one" in AC26 and V9-V17 as one owner,
  never a duplicate, at most one exported, and exactly one recorded while the process lives. A crash or a
  full export queue between commit and emission loses the span. AC26 stays FAIL until the owner accepts this
  reading.
- Decision 4 / #1596: the outcome of a claim-failure cancellation is decided in #1596, which this run could
  not read. This proposal assumes `failed` with reason `claim_failed`, which matches what `release()`
  already records for a terminal pre-handoff release. If #1596 is not merged before slice S3, its change
  ships as the first commit of S3.
- V14 is proposed as a pinned absence rather than a fix. The owner must accept it explicitly. Otherwise a
  follow-up would need a migration that stores the tool start on the row.
- Decision 3: metrics on E1-E8 stay unchanged (no new unanswered observation or failure count). That keeps
  AC30 intact but leaves those paths visible only in traces. A metric change would need its own approved
  amendment.
- The exact wire-contract exceptions for V15 (for example the job id inside the signed pa-job token on
  worker-called routes) are listed by the implementer per route. A route that needs an exception not
  covered by the existing contract is a finding, not an exception.
