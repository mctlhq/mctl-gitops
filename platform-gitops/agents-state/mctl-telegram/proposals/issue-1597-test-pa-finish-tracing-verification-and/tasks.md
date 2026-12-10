# Tasks: issue-1597-test-pa-finish-tracing-verification-and

Conventions for every task:

- Store tests run as `sqlite` and `postgres` subtests on a fresh schema, using the helpers named in
  requirements R0. Never use `newPostgresTestStore` or the `internal/pa/connection` / `internal/pa/linking`
  helpers.
- Synthetic fixtures only: the personas Alice, Bob, Carol and Dana, with ids checked with `git grep`.
- No sleeps as synchronisation. No new `t.Skip`.
- Each PR records the red run (on the stated mutation) and the green run in its body, links `-v` output
  with no `SKIP`, uses `Refs` for #1597, #1582 and #1566, and lists the open boxes.

## S0 (comment, no merge)

- [ ] 1. V0 dependency evidence. Post a comment on #1597 with the following, generated from a clean
  checkout, plus the exact commands:
  - `git diff 1afa65c5 be0492f1 -- go.mod go.sum`;
  - the new indirect modules (`go list -m all` at both commits, diffed);
  - `CGO_ENABLED=0 go build -trimpath -o` sizes of `./cmd/server` and `./cmd/agent-worker` at both commits.

  DoD: the comment link is in the PR A body and the V0 box links it.

## PR A = S1 + S2 (V1-V8, V15)

- [ ] 2. V1(b) fix: in `internal/pa/runloop.go` `AdmitToolCall`, pass `errored` true for `ResultDenied` to
  `spans.step`. DoD: `TestSpans_DeniedTool` (a)(b)(c) green on both dialects. Red runs: (a) the dispatcher's
  initial result changed from `denied` to `ok`; (b) the fix reverted.
- [ ] 3. V2 alignment: in `internal/agentworker/paspans.go` `spanStage`, do not set Error for
  `PAResultApprovalPending`. DoD: `TestSpans_ApprovalPending` green; red when the result is changed to
  `ok`.
- [ ] 4. V3: `TestSpans_TurnTimeout` (server and worker parts). DoD: green on both dialects; red when the
  reason is dropped, and red when `timeout` is removed from the worker's result set.
- [ ] 5. V15: `TestSpans_NoLeakage`, using recording fakes for:
  - the downstream MCP server (`internal/pa/connector`);
  - the model provider (`internal/agentworker/openaiclient.go`);
  - the Bot API sender;
  - the worker-called routes.

  It searches headers and bodies for the test trace id, span ids and job id, with a per-route exception
  table limited to what the wire contract requires. It also walks the exported OTLP payload: attribute keys
  in `RunAttrKeys()`, closed values, no events, empty status descriptions. DoD: green; red for each of three
  mutations: the trace id in one outbound body, a `traceparent` header on one request, a free-form attribute
  value.
- [ ] 6. Export `telemetry.NewTestProvider` (a wrapper over `build`) in `internal/telemetry`. DoD: used by
  tasks 7 and 10, and documented as test-only.
- [ ] 7. V4 (depends on 6): `TestSpans_BlackholeCollectorRunLoopUnchanged`, with queue 4 and batch 2. It
  covers the blackhole and a 503 collector. DoD: claim, reply and delivery each within 250 ms of an in-test
  tracing-off baseline; rows and outcomes equal; drop counter equals the spans not exported; stable over
  `-race -count=20`; red with a blocking export on the request path.
- [ ] 8. V5: `TestSpans_SetupFailureAndBadContextUnchanged`. DoD: green; red when the claim is refused on a
  parse failure.
- [ ] 9. V6: extract `paTracer(prov)` in `cmd/server` and in `cmd/agent-worker`. Add
  `TestPATracer_DisabledIsNil` (flag unset, `false`, `true` with an empty endpoint,
  `OTEL_SDK_DISABLED=true`) and `TestPAE2E_TracingOffOpensNoConnection` (`forEachPAStore`; a listener counts
  connections; a store wrapper counts `PAJobTraceContext` reads; shutdown deadline against the blackhole).
  DoD: green; red in each binary when the `Enabled()` guard is removed.
- [ ] 10. V7 (depends on 6): `TestSpans_GoldenControlTable`. It covers claim, turn, tool, reply and draft
  cases, including every stop label and release mode, under no tracer, a recording tracer and a dropping
  provider. The compared values are literals. DoD: green; red under tracing-only mutations (changed release
  mode; changed refusal stop label).
- [ ] 11. V8: package `internal/telemetry/telemetrytest` with the `MCTL_TEST_PA_TRACER=record` switch,
  wired into the `internal/pa` and `internal/agentworker` test harnesses, plus `TestRecordingSwitchRecords`.
  Convert the existing span tests in `internal/pa/spans_test.go` and `trace_test.go` to `onDialects`
  subtests. DoD: both suites green with the switch off and on; CI runs the switch-on job; the PR names
  `internal/db` as taking no tracer; red when the switch is on and the recorder is not wired.

## PR B = S3 (production fix: V10, V12, V14, V16, V17)

- [ ] 12. #1596 packaging. If #1596 has not merged, the first commit adds `Reason jobs.FailureReason` to
  `jobs.Notice`, set by `ExpirePAJobs` (`lease_expired`), `backoffPAJob` (`claim_failed`) and
  `ReleasePAClaim` (`claim_failed`). `serveClaim` uses `n.Reason` for `timer.ended`, `recordFailure` and the
  outcome decided in #1596 (default `failed`). DoD: V17 `TestSpans_ClaimFailureCancellation` green; red
  when reverted. The metric label change is listed in the PR body.
- [ ] 13. Add `internal/pa/jobs/ended.go` (`Ended`, `EndCause`, `EndedSink`, `WithEndedSink`,
  `EndedSinkFrom`). DoD: unit tests for stage, reset, promote, drain and per-job-id dedup.
- [ ] 14. (Depends on 13.) Store recording in `internal/db/pa_jobs.go` and `pa_convo.go`, active only when
  a sink is present. The writers:
  - W1 `cancelPAJobs`: a per-status `UPDATE ... RETURNING`, staged, with a cause per caller;
  - W2 `ExpirePAJobs`: `RETURNING` gains `attempts, created_at_ms`;
  - W3 `backoffPAJob`, W4 `claimPicked`, W5 `runGate`, W6 `ReleasePAClaim` (whenever `next == cancelled`):
    `Committed` after commit, guarded by `RowsAffected`.

  DoD: `internal/db` tests on both dialects show one `Ended` per affected row with the right `WasClaimed`,
  `Attempt` and `Cause`; none on rollback; none on zero rows affected; executed SQL identical to the
  baseline when no sink is installed.
- [ ] 15. (Depends on 14.) Run-loop emission:
  - add `runSpans.ended` and `RunLoop.emitEnded`;
  - add `RunLoop.withEnded` and `RunLoop.PrepareUpdate`;
  - add `WebhookConfig.Prepare`, wired in `cmd/server/pa_wiring.go`;
  - `TypingAfter` promotes and emits; `HandleUpdate` resets staged entries;
  - replace `spanFinish` / `spanRelease` in `serveClaim`'s notice loop, `release` and `endRun`;
  - add `emitEnded` to `RecordToolResult` and `typing.check`.

  No `runTimer` or `recordFailure` change outside task 12. DoD: V16 `TestSpans_TerminalOwnership`
  (E1-E8 + principal disable; claiming and non-claiming process; claimed and queued) is green with the
  literal outcome/reason table from design.md. It is red when each path's emission is removed in turn.
- [ ] 16. V16b: `internal/db/pa_jobs_owner_test.go` `TestPAJobStatusWritersHaveOwners` (`go/ast` scan plus
  owner table). DoD: green; red when a dummy `UPDATE pa_jobs SET status` is added in a new function. The
  owner table is copied into the PR body. Account deletion and sweep are stated as non-transitions.
- [ ] 17. V10 `TestSpans_RestartThenLeaseExpiry` and V12 `TestSpans_SplitReplicaCancel` (`/new`,
  `/forget`, withdrawal). DoD: both fail on `main` and pass with tasks 14-15; red when the fix is reverted.
- [ ] 18. V14 `TestSpans_NonClaimingStepAbsence`: the pinned absence of `pa.tool.dispatch`,
  `pa.mcp.call` and step spans on a non-claiming process. Add the runbook sentence. DoD: green; red when a
  tool span is emitted on the non-claiming process; owner acceptance recorded in the PR.

## PR C = S4 (V9, V11, V13; test only)

- [ ] 19. V9 `TestSpans_RestartBeforeClaim` and `TestSpans_RestartAfterClaim`, plus the P1 wording
  amendment from design.md in the PR body. DoD: green; red when the attempt observation is always
  `complete`.
- [ ] 20. V11 `TestSpans_SplitReplicaAlternating` and `TestSpans_SplitReplicaConcurrentReply`. DoD: one
  `pa.job`, one terminal observation, unique span ids, one settlement. Red when the attempt observation is
  always `complete`, and red when the request answered `stale` also emits terminal spans.
- [ ] 21. V13 `TestSpans_CrossReplicaMatrix`, with every row listed in requirements V13. DoD: green. Red on
  each of three mutations: the attempt id made independent of the attempt number; terminal spans emitted by
  a caller that affected no row; the fenced step span removed.

## Tests

- [ ] T1. `TestSpans_DeniedTool` (V1)
- [ ] T2. `TestSpans_ApprovalPending` (V2)
- [ ] T3. `TestSpans_TurnTimeout` (V3)
- [ ] T4. `TestSpans_NoLeakage` (V15)
- [ ] T5. `TestSpans_BlackholeCollectorRunLoopUnchanged` (V4)
- [ ] T6. `TestSpans_SetupFailureAndBadContextUnchanged` (V5)
- [ ] T7. `TestPATracer_DisabledIsNil`, `TestPAE2E_TracingOffOpensNoConnection` (V6)
- [ ] T8. `TestSpans_GoldenControlTable` (V7)
- [ ] T9. `TestRecordingSwitchRecords` and the existing span tests as dialect subtests (V8)
- [ ] T10. `TestSpans_TerminalOwnership`, `TestPAJobStatusWritersHaveOwners`, `EndedSink` and store `Ended`
  tests (V16)
- [ ] T11. `TestSpans_ClaimFailureCancellation` (V17)
- [ ] T12. `TestSpans_RestartThenLeaseExpiry` (V10), `TestSpans_SplitReplicaCancel` (V12)
- [ ] T13. `TestSpans_NonClaimingStepAbsence` (V14)
- [ ] T14. `TestSpans_RestartBeforeClaim`, `TestSpans_RestartAfterClaim` (V9)
- [ ] T15. `TestSpans_SplitReplicaAlternating`, `TestSpans_SplitReplicaConcurrentReply` (V11)
- [ ] T16. `TestSpans_CrossReplicaMatrix` (V13)
- [ ] T17. `go vet`, `golangci-lint`, and `go test -race -timeout 20m ./...` with a PostgreSQL URL, green on
  each PR.

## Rollback

- Tracing is off in every deployed environment, so no rollback touches configuration.
- PR A and PR C are test-heavy. If a test proves flaky, revert the merge commit. The production parts of
  PR A only affect span status: `AdmitToolCall`'s `errored` flag, the worker's `approval_pending` status,
  and the exported test provider.
- PR B: revert its merge commit (`git revert -m 1 <merge>`). With tracing off, the sink is never installed,
  so even before a revert the deployed behaviour is today's. A revert restores the old `spanFinish` call
  sites. If the #1596 commit is reverted with it, the E11 metric label returns to `lease_expired`; this is
  noted in the revert PR. No migration is involved, so no data rollback is needed.
- AC26 returns to FAIL on any revert of PR B.
