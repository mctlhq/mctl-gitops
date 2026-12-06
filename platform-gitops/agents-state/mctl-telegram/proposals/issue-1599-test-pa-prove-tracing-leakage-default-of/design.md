# Design: issue-1599-test-pa-prove-tracing-leakage-default-of

## Current state

Pinned at `main` `1b3f359`, the commit of the clone.

- `internal/telemetry/telemetry.go`:
  - `Setup` returns `disabled()` unless `cfg.Enabled`, the endpoint is non-empty and `OTEL_SDK_DISABLED` is not
    `true`.
  - An endpoint rejected by `endpointURL` logs `"pa tracing disabled: setup failed", "reason", "endpoint"`.
  - The OTLP HTTP exporter is built inline with `WithTimeout(exportTimeout)`, retry disabled, empty headers and
    `exportClient()` (no proxy, no redirect), then passed to `build(cfg, exp, queueSize, batchSize,
    batchInterval, exportTimeout)`.
  - `NewProvider(exp)` is a synchronous test provider.
  - The exporter options are not reusable from a test, so V4 today would need its own exporter, which the issue
    forbids.
- `internal/telemetry/drop.go`: `dropProcessor` has a bounded non-blocking queue and counts every span not
  confirmed exported. This is the "drop counter" of V4.
- `cmd/server/main.go:158-165`: calls `telemetry.Setup(...)` inline, then
  `if traceProv.Enabled() { paTracer = traceProv.Tracer() }`. `paTracer` is passed to `buildPA`.
- `cmd/agent-worker/main.go:118-131`: parses `PA_TRACING_ENABLED` with `envBoolStrict`, calls `telemetry.Setup`
  inline, `if prov.Enabled() { w.Tracer = prov.Tracer() }`, and runs `prov.Shutdown` after `serveLoop`. Neither
  binary has a testable wiring function, which V6 needs.
- `internal/pa/runloop.go`:
  - `AdmitToolCall` (around lines 1333-1365) maps a store refusal to `ResultDenied`, or `ResultFenced` when
    `isStale(err)`, and calls `l.spans.step(..., false)`. `errored` is `false` for both. This is the V1(b) defect.
  - A tool outside `job.tools` returns `jobs.ErrToolNotInSet` before the store and before any span (V1(c)).
  - `RunLoopConfig` carries `Tracer trace.Tracer` (line 172) and `Tracing TracingConfig` (line 168).
- `internal/pa/spans.go`: `RunAttrKeys()` (line 60), the closed result set including `ResultApprovalPending`
  (line 79), and `step`/`emit` taking an `errored` flag. `toolDone` already uses
  `errored := result != ResultOK && result != ResultApprovalPending` (line 409). That is the server-side rule V2
  aligns the worker to.
- `internal/agentworker/paspans.go`: `spanStage` sets `codes.Error` whenever `result != PAResultOK`, so
  `approval_pending` is Error. This is the V2 defect. `paSpanResults` includes `PAResultTimeout` (used by the V3
  red mutation).
- `internal/pa/trace.go`: `TracingConfig{Enabled, Ratio, Draw}` and `sampled()`.
- `internal/pa/typing.go:208`: `draftID(job) = job`. This is the V15 wire exception for the Bot API draft call.
- Test helpers with a fresh PostgreSQL schema:
  - `internal/pa/outbox_probe_test.go`: `newPostgresStore(t)` (line 31) and `onDialects` (line 70);
  - `internal/pa/dispatch_acceptance_test.go`: `forEachDialect` (line 60);
  - `cmd/server/pa_writes_test.go`: `forEachPAStore` (line 295);
  - `internal/db/pa_outbox_conversation_test.go`: `emptyPostgresSchema` (line 315), with `db.MigrateCached`
    (`internal/db/migrate_cached.go`).
  - The `internal/pa/connection` and `internal/pa/linking` helpers of the same names use the default schema and
    are not reused.
- Existing span tests:
  - `internal/pa/spans_test.go`: `TestSpans_RunWithToolTree`, `NoToolAndUnsampled`, `FailedRun`,
    `ConcurrentWorkerIsolation`, `ToolDispatchResultIsTheCall`, `WorkerJobContextCarriesNoSpan`;
  - `internal/pa/trace_test.go`: `TestSpans_DeliveryReadOnlyWhenEnabled`, `ControlBehaviourUnchanged`,
    `DeliveryTraceReadBounded`, `LeaseExpiryParentage`, `RetryAndFencedParentage`, `FencedStepParentage`.
  - Today they are not split into dialect subtests.
- `.github/workflows/build.yml`, required `test` job:
  - has a `postgres` service and `TEST_DATABASE_URL`;
  - runs `go test -race -timeout 20m ./...` (no `-v`, no `-json`);
  - has a step "postgres-backed tests must not skip" that greps `-v` output only for
    `./internal/db/ ./internal/oauth/ -run 'Postgres|TestOpenPool'`.
- `MCTL_TEST_PA_TRACER` does not exist anywhere yet.

Deployed state checked:
- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram/values.yaml`, `labs/mctl-telegram-preview/values.yaml`,
  `labs/agent-worker-pa/values.yaml`, `labs/agent-worker-pa-preview/values.yaml`,
  `labs/agent-worker-preview/values.yaml` and `labs/agent-worker-managed-preview/values.yaml`: grep for
  `TRACING|OTEL` found no match. `PA_TRACING_ENABLED` and `OTEL_EXPORTER_OTLP_ENDPOINT` are not set in any
  deployed environment, so tracing is off everywhere, as the issue requires. This proposal does not touch gitops.
- mctl MCP tools were not called. The gitops read was enough, and this change has no deploy-side effect.

## Proposed solution

### 1. Production fixes (scope items 1-2)

- `internal/pa/runloop.go` `AdmitToolCall`: pass `errored = (res == ResultDenied)` to `l.spans.step`. `fenced`
  keeps `false`.
- `internal/agentworker/paspans.go` `spanStage`: set Error only when
  `result != PAResultOK && result != PAResultApprovalPending`. This mirrors `spans.go:409`.

### 2. Wiring helpers (scope item 3)

- `internal/telemetry`:
  - Extract `newExporter(target string, timeout time.Duration) (sdktrace.SpanExporter, error)` carrying all the
    production options (no retry, empty headers, `exportClient()`).
  - Add an exported constructor, for example `NewTestProvider(cfg Config, queue, batch int, interval, timeout
    time.Duration) (*Provider, error)`. It runs the same `endpointURL` check and `newExporter`, then `build`.
  - `Setup` calls the same pair with the production constants. Behaviour is unchanged.
  - Both V4 and V7 (the "provider that really drops") use this constructor.
- Server: add `paTracer(ctx, cfg, m) (*telemetry.Provider, trace.Tracer)` in `cmd/server` (a small file, for
  example `cmd/server/patracer.go`). It holds the `Setup` + `Enabled()` guard.
- Worker: add an equivalent exported helper in `internal/agentworker` (for example `PATracerFromEnv(m)
  (*telemetry.Provider, trace.Tracer)`), including the `envBoolStrict` handling. Its test lives in
  `internal/agentworker`.
- Both `main.go` files call only these helpers.
- `TestPATracer_DisabledIsNil` also parses both `main.go` files with `go/ast` and asserts:
  - `telemetry.Setup` is not called directly;
  - `.Tracer()` of a provider is obtained only through the helper.

  This makes "main bypassing the helper" red.

### 3. Tests (no production change)

- `internal/pa/spans_leak_test.go` (V1, V2, V3, V15):
  - Built on the run-loop + agent-worker end-to-end harness already used by `worker_tools_e2e_test.go`,
    `worker_approval_e2e_test.go` and `streaming_tools_e2e_test.go`, extended with recording `httptest` fakes.
  - Every recorded request keeps its headers and body. Pa-job token payloads are base64-decoded before searching.
  - The exception table is `map[route]map[field]reason`.
  - Distinctive ids are used: a job id such as `7300421`, and a fixed trace id from a deterministic generator.
  - A shared `assertRunSpans(t, spans)` helper enforces the common span rules.
  - The V15 payload checks (resource attributes, attribute keys and values, events, links, status descriptions)
    run on the OTLP request decoded by a fake collector, exported through the shared `internal/telemetry`
    constructor, not on an in-memory exporter. A route or field that needs an exception outside the two listed
    ones is a finding, not a new table entry.
- `internal/pa/spans_blackhole_test.go` (V4, V5):
  - The blackhole is a `net.Listener` that accepts and never reads or writes. The 503 collector is an
    `httptest.Server`.
  - The baseline and the traced run use identical fixtures, and each phase is timed. Synchronisation uses
    channels, not sleeps.
  - The drop count is read from a fake `DropCounter`.
- `internal/pa/spans_golden_test.go` (V7):
  - A table of cases × {nil tracer, recording tracer, dropping provider}. Each row has literal expected values.
  - The claim-failure rows carry a `// #1596: today's behaviour, not an approved value` comment.
- `cmd/server` (V6 `TestPAE2E_TracingOffOpensNoConnection`):
  - Uses `forEachPAStore` and a counting listener as the would-be collector.
  - Asserts zero accepted connections.
  - A store wrapper counts trace-context reads made for spans.
- `internal/agentworker` V1/V2/V3 worker assertions live with the e2e tests above. The `spanStage` unit assertion
  goes into a new `paspans_test.go`.
- V8:
  - A test-only helper `testTracer(t)` per wired package (`internal/pa`, `internal/agentworker`, and each
    `internal/pa/...` subpackage whose harness takes a tracer). It reads `MCTL_TEST_PA_TRACER`. For `record` it
    returns a recorder-backed tracer from `telemetry.NewProvider`, and the `TracingConfig` with `Ratio: 1`.
  - The harnesses take it as their default in place of nil, applied before test options, so a test that sets its
    tracer (including explicit nil) keeps it. Tests that assert tracing-off behaviour set nil explicitly.
  - One `TestPATracerSwitch_Demonstration` per wired package fails when the switch is on and the recorder holds
    zero spans, and logs `recorded_spans=N`.
  - `internal/db` takes no tracer and is named as such in `required.txt` comments and in the commit message.
- The twelve existing `TestSpans_*` tests are wrapped in `onDialects` / `forEachDialect`. Each postgres leg
  asserts its dialect, for example with `SELECT version()` containing `PostgreSQL`, or the store's dialect
  accessor if one exists.

### 4. CI enforcement (scope item 4)

- `scripts/pa-test-guard/main.go` (package main, stdlib only):
  - reads `go test -json` on stdin and the list path from a flag;
  - list format: `package TestName store|plain`;
  - implements every failure rule of the issue, including truncation: a package with no terminal
    `pass`/`fail`/`skip` action, or an unparsable line;
  - treats `skip` as a failure only when the event names a test: `cmd/ci-anchor` and `cmd/glovo-mcp` have no test
    files and emit a package-level `skip`;
  - prints `PASS|FAIL|MISSING <package> <test>` per entry and subtest.
- `scripts/pa-test-guard/guard_test.go`: synthetic inputs for each bad case and the good case. It runs under the
  ordinary `go test ./...`.
- `scripts/pa-test-guard/required.txt`: the V1-V7 and V15 entries (`TestSpans_NoLeakage` included) and the twelve
  existing span tests, all `store` except pure-unit tests such as the AST check (`plain`). Where one test name
  exists in two packages, each package has its own entry.
- `scripts/pa-test-guard/demo.txt`: one `plain` entry per demonstration test of a wired package, read by `-demo`.
- `build.yml`, inside job `test`, after the existing tests. Three steps:
  1. `set -o pipefail; go test -count=1 -json -run '<anchored alternation of listed names>' ./internal/pa/...
     ./internal/db/ ./internal/agentworker/ ./cmd/... | go run ./scripts/pa-test-guard -list
     scripts/pa-test-guard/required.txt`.
  2. `go test -race -count=20 -run '^TestSpans_BlackholeCollectorRunLoopUnchanged$' ./internal/pa/`.
  3. `MCTL_TEST_PA_TRACER=record go test -count=1 -json ./internal/pa/... ./internal/db/ ./internal/agentworker/`,
     piped to the guard in a `-demo` mode with `-list scripts/pa-test-guard/demo.txt` and `pipefail`. That mode
     requires a pass and a logged `recorded_spans=N>0` for each demonstration test in the list, fails on any `fail`,
     truncated output or non-zero exit, and does not fail on skips.

## Alternatives

- New separate CI job for the guard: rejected. It would not be a required check (the issue requires the existing
  `test` job).
- Extending the existing grep-based "must not skip" step to more packages: rejected. Grep on `-v` text cannot
  attribute a subtest to its package, cannot detect truncation, and misses indented subtest skips (see the
  comment in `build.yml`).
- A test-only OTLP exporter for V4/V7: rejected. The issue requires the production options through a shared
  constructor, so the test proves the deployed exporter's non-blocking behaviour.
- Fixing other failing criteria found along the way: rejected by scope. They are reported as findings.

## Platform impact

- No migrations. No runtime behaviour change except span status for `denied` (server) and `approval_pending`
  (worker). Tracing is off in all deployed environments, so there is no observable production effect.
- CI time grows: one filtered `-json` run, `-race -count=20` of one test, and one record-mode run of three
  package trees. That stays within the existing 20m-scale budget, but the record step re-runs large suites.
  Mitigation: the record step uses no `-race`.
- Risks and mitigations:
  - V4 timing flakiness: fixed 250 ms bound with channel synchronisation. Amended only on observed flakiness, with
    approval.
  - PostgreSQL legs skipping silently: closed by the guard.
  - Implementer cannot run PostgreSQL: CI and the operator agent run prove it.
- Every merge to `main` deploys preview. Merge only on `merge:owner-go`.
