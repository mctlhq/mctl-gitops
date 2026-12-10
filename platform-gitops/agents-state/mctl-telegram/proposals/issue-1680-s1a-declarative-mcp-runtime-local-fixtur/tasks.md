# Tasks: issue-1680-s1a-declarative-mcp-runtime-local-fixtur

All work is inside `spike/mcpdecl/` plus three CI steps in
`.github/workflows/build.yml`. The root `go.mod`, root `go.sum`, every
`Dockerfile*` and the production build stay unchanged; no `go.work` is
committed.

- [ ] 1. Create the nested module `spike/mcpdecl/` (module
  `github.com/mctlhq/mctl-telegram/spike/mcpdecl`, `go 1.26.0`) with
  `README.md` stating its spike status, and pin mcp-go v1.7.0, go-sdk v1.9.0,
  `gopkg.in/yaml.v3` v3.0.1 and OpenTelemetry v1.47.0 (`otel`, `sdk`,
  `sdk/metric`, `trace`). Commit the four normative fixture files verbatim from
  issue #1680 under `fixtures/catalog-a/` and `fixtures/catalog-b/`. — DoD:
  `go mod tidy` leaves only the allowlisted direct requirements;
  `git diff --stat` shows no change outside `spike/mcpdecl/`; the fixture files
  are byte-identical to the issue blocks.
- [ ] 2. `canon/`: closed YAML (yaml.v3 Node walk) and JSON (token walk)
  decoders to the JSON data model, I-JSON number checks, RFC 8785 JCS, and
  SHA-256 digests (content, compiler-input, revision) (depends on 1). — DoD:
  RFC 8785 appendix vectors pass; the six normative digests in design.md are
  reproduced; key order and whitespace variants hash identically; anchors,
  aliases, tags, merge keys, non-string keys, duplicate keys, non-JSON
  scalars and out-of-range numbers are refused with named rules.
- [ ] 3. `schema/`: the S1a JSON Schema subset compiler and validator exactly
  as listed in design.md, reporting pointer and keyword only (depends on 2). —
  DoD: every listed keyword validates; every excluded keyword, including local
  and remote `$ref`, is refused with `schema_outside_subset`; unbounded
  strings and arrays are refused; no error message contains an instance value.
- [ ] 4. `definition/`: v1alpha1 types, `Load(dir, expectedRevision)`, the
  validator and `LoadError{Rule, Path}` with the closed rule set of design.md
  (depends on 2, 3). — DoD: both normative fixtures load with their table
  revision digests; each refusal case of S1a-T4 yields its own rule name.
- [ ] 5. `resolver/`: typed static resolver (`list`, `getByKey`, `fields`
  projection), HMAC-bound opaque cursor, and the tenant/endpoint/revision/
  tool/args-keyed cache behind a `Resolver` interface (depends on 4). — DoD:
  projections never include fields outside `fields`; missing fields stay
  missing; `not_found` for a missing key; tampered or foreign cursors are
  `invalid_input`.
- [ ] 6. `telemetry/` and `core/`: allowlist slog handler, OTel tracer and
  meter with attribute allowlist, correlation ids, typed outcomes, and the
  transport-neutral steps 5-9 (input validation, concurrency with
  `callTimeout`, resolver, output validation) (depends on 3, 5). — DoD: unit
  tests cover every outcome; no sink attribute outside the allowlist can be
  emitted.
- [ ] 7. `adapter/mcpgo/` and `adapter/gosdk/`: register tools with raw
  schemas, stateless Streamable HTTP with JSON responses, loggers through the
  allowlist handler, result construction (`structuredContent` plus one
  mirrored text item, no `_meta`) and the `maxResponseBytes` bound on the
  SDK-marshalled `result` (depends on 6). — DoD: both adapters negotiate
  `2025-11-25` in `initialize`; neither requires nor mints `Mcp-Session-Id`;
  `mcp-go`'s `WithRecovery` is not used.
- [ ] 8. `runner/` and `cmd/mcpdecl-local/`: route table, steps 1-4 (tracing,
  typed recovery, path-only endpoint binding with 404 before body read, capped
  body read with 413 before parsing), SDK selection, and fail-closed startup
  (depends on 7). — DoD: `runner.New` returns the `LoadError` and no handler
  for any refused route; `cmd/mcpdecl-local` listens on 127.0.0.1 only and
  exits non-zero on a load error.
- [ ] 9. `sitehandler/`: the option A hand-written catalog-A handler on its own
  route (mcp-go v1.7.0), plus `BenchmarkCall` for it and for the runner on both
  SDKs (depends on 8). — DoD: S1a-T1 and S1a-T8 run against it and their
  outcomes are recorded; lines of code, direct dependencies, latency,
  allocations and the controls checklist are recorded in `RESULTS.md`.
- [ ] 10. `s1a/` suite: S1a-T1..T9 table-driven over both SDKs with the
  reviewed route table holding the revision digests; `netobs/` positive
  control, trace checker and `scripts/netobs.sh` for S1a-T10, plus the
  build-level model-client and dependency allowlist test (depends on 8). —
  DoD: `go vet ./...` and `go test -race -count=1 ./...` pass in
  `spike/mcpdecl`; `scripts/netobs.sh` with `MCPDECL_REQUIRE_NETOBS=1` passes
  locally on Linux with `unshare` and `strace`.
- [ ] 11. CI: in `.github/workflows/build.yml` job `test-core`, after the
  `provider/glovo` steps, add "Vet mcpdecl spike nested module", "Test mcpdecl
  spike nested module with race detector" (`working-directory:
  spike/mcpdecl`) and "mcpdecl S1a-T10 network observation"
  (`MCPDECL_REQUIRE_NETOBS=1`) (depends on 10). — DoD: the required `test`
  check is green on the PR with all three steps executed; no other job,
  Dockerfile or root module file changed.
- [ ] 12. `RESULTS.md`: per-SDK pass/fail for S1a-T1..T10, the pinned protocol
  version with the source references of design.md, exact per-SDK "tool not
  found" and unsupported-version envelopes, the site-handler comparison, and
  any SDK behaviour that deviated from the contract (depends on 9, 10, 11). —
  DoD: every S1a test has an entry for both SDKs; nothing is marked passed
  that was `NOT_RUN`; S1a makes no SDK choice.

## Tests

Oracle: exact JSON-RPC envelopes against protocol version `2025-11-25`, local
in-process fixtures only, sentinel scans over every captured response byte,
log record, span and metric. Each test runs once per SDK (`mcp-go`,
`go-sdk`) unless noted. The run fails on any unexpected outbound request, any
model call, or a sentinel where design.md forbids it.

- [ ] T1. (S1a-T1) Basic protocol: `initialize` returns `2025-11-25`;
  `tools/list` returns exactly the declared tools with input and output
  schemas JSON-equal to the definition's; `tools/call catalog_get_project
  {"name":"alpha"}` on A returns `structuredContent` equal to
  `{"name":"alpha","title":"Alpha (catalog A)","summary":"Synthetic project
  alpha as catalog A describes it.","links":["https://catalog-a.example.test/projects/alpha"]}`;
  `catalog_list_projects {}` on A returns both items projected to
  `name, title, links` with `beta`'s `links: []` kept and no `summary`; no
  `Mcp-Session-Id` header is required or returned. The unsupported-version
  answer of each SDK is recorded.
- [ ] T2. (S1a-T2) Endpoint separation: A and B served in one process; route A
  lists only `catalog_list_projects` and `catalog_get_project`;
  `catalog_list_releases` called on route A returns the SDK's exact "tool not
  found" error; an unbound route returns 404 with no tool names; a `Host`
  header naming B on route A is refused 403 with default rebinding protection
  and, with protection relaxed, lists exactly A's tools.
- [ ] T3. (S1a-T3) Same-key cache isolation: `catalog_get_project
  {"name":"alpha"}` called twice on A and twice on B returns "Alpha (catalog
  A)" and "Alpha (catalog B)" respectively; a counting resolver records exactly
  one resolution per endpoint; neither is ever served from the other's entry.
- [ ] T4. (S1a-T4) Loader refusals, one case each, `runner.New` returns an
  error naming the rule and no handler: unknown key at top level and nested;
  duplicate key in one object; duplicate tool id; `effect: write`; a schema
  outside the subset and a remote `$ref`; unknown `op`; expression-shaped
  selector string; missing collection; missing field; missing `outputSchema`;
  a `targets` member and a fetchable URL in another field (while `resource`
  and `aliases` URLs are accepted); a missing limit, an out-of-range limit, and
  `onOversize: truncate`; content digest mismatch; revision digest mismatch
  against the route table; compiler-input digest mismatch; a definition naming
  its own revision digest. A key-order and whitespace variant of each
  normative fixture has the same three digests.
- [ ] T5. (S1a-T5) `invalid_input` with zero resolver calls for a wrong type,
  an unknown property, an over-long string and a pattern violation. Unbound
  route with a large body: 404 and a counting body reader records zero bytes.
  Bound endpoint with a body over `min(maxRequestBytes, global cap)`: 413
  before JSON parsing, reader records at most cap + 1 bytes; run once with the
  endpoint limit smaller and once with a test-lowered global cap smaller.
- [ ] T6. (S1a-T6) Response size and pagination: `maxResponseBytes` counts the
  UTF-8 bytes of the JSON-RPC `result` member as written (content,
  `structuredContent`, `_meta`; not envelope or framing); a boundary fixture
  sized from a wire capture passes at exactly the limit and returns
  `response_too_large` with nothing partial at one byte more; a 120-item
  test-only catalog returns pages of at most `maxItemsPerPage`; the cursor is
  opaque and at most 128 characters; a tampered cursor and a cursor from the
  other endpoint return `invalid_input`.
- [ ] T7. (S1a-T7) A barrier resolver holds `maxConcurrentCalls` calls in
  flight (4 on A, 2 on B); one more call on the same endpoint returns
  `quota_exceeded`, while a call on the other endpoint is not refused; after
  release the held calls succeed; a call blocked past `callTimeout`
  (test-variant `callTimeout: 100ms`) returns `timeout`.
- [ ] T8. (S1a-T8) Sinks, with sentinels planted as in design.md: panic value
  sentinel yields only `internal` with tool id and correlation id and appears
  in no response or sink; malformed-request sentinels (invalid JSON, unknown
  method, unknown tool name, bad header) appear in no log, span or metric;
  a `summary` sentinel appears only in `structuredContent` and the mirrored
  text of the success response; an `internalNote` sentinel on an otherwise
  returned item appears nowhere in the complete response bytes or any sink.
- [ ] T9. (S1a-T9) A resolver variant returning an undeclared property, and one
  returning an over-long `title`, each yield `schema_violation` with no result
  data.
- [ ] T10. (S1a-T10) No outbound activity and no model: `scripts/netobs.sh`
  records the positive control (non-loopback connect to `192.0.2.1:443` and a
  port-53 send) and then zero non-loopback connects and zero DNS sends for the
  whole suite; counting transport and resolver record zero; `go list -deps
  -test ./...` contains no model-client import path and `go.mod` direct
  requirements equal the allowlist. Locally without `unshare`/`strace` the
  process-level part reports `NOT_RUN`; in CI it must run.
- [ ] T11. Build boundary: on the PR, `git diff --name-only origin/main` lists
  only `spike/mcpdecl/**` and `.github/workflows/build.yml`; no `go.work`
  exists; root `go build ./...` and the root test shards are unaffected.

## Rollback

S1a is additive and deploys nothing. To roll back, revert the merge commit:
it removes `spike/mcpdecl/` and the three CI steps in
`.github/workflows/build.yml`. No production binary, image, gitops value,
database or tenant is affected, so no runtime rollback is needed. If only the
T10 CI step is unworkable on hosted runners, the step can be reverted alone;
T10 is then recorded as `NOT_RUN` in `RESULTS.md` and must not be counted as
passed by task 5 of #450.
