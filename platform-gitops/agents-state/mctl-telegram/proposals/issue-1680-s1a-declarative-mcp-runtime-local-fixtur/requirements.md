# S1a: declarative MCP runtime local fixtures as a nested Go module

## Context

mctlhq/.github#450 (the declarative MCP runtime spike) decided that the
reusable unit is a versioned contract, `MCPServerDefinition` v1alpha1, plus a
validator that links a definition to its inputs by digest. Its task 4, slice
S1a, is a local-fixtures-only prototype of that contract. The owner gave the GO
for task 4 on 2026-12-07 and chose mctlhq/mctl-telegram as the host, as a
nested Go module, so that the production module and its pinned
`github.com/mark3labs/mcp-go` v1.4.0 stay untouched. Issue
mctlhq/mctl-telegram#1680 asks for S1a's own implementation proposal; this is
it. Implementation starts only after the owner approves this proposal.

S1a matters because task 5 of #450 chooses the Go MCP SDK (mcp-go v1.7.0 or the
official `github.com/modelcontextprotocol/go-sdk` v1.9.0) and decides between
`SHARED_SDK` and `REUSE_SITE_HANDLERS` from S1a's evidence. S1a must therefore
run identical fixtures, against one pinned MCP protocol version, on both SDKs,
measure a separately routed site handler for comparison, and prove the
contract's safety rules (closed decoding, three digests, read-only tools,
typed errors, allowlisted telemetry, no outbound activity) with tests S1a-T1
to S1a-T10. Source of truth: mctl-gitops `03f3d75c`, proposal digest
`sha256:bc51423f...4b60b3`, design.md sections "MCPServerDefinition (v1alpha1,
revised sample)", "Digest contract", "Redaction, telemetry and tenant audit"
and "Exact minimal next slice: S1a", and tasks.md task 4 and S1a-T1..T10. The
binding parts are restated in design.md of this proposal and are not weakened.

## User stories

- AS the #450 owner I WANT both candidate Go MCP SDKs to serve the same two
  fixture catalogs against one pinned protocol version SO THAT task 5 can choose
  the SDK from measured evidence rather than assumption.
- AS the #450 owner I WANT the cost of a separately routed, hand-written site
  handler recorded next to the contract runner SO THAT the
  `REUSE_SITE_HANDLERS` alternative is decided on numbers.
- AS a platform reviewer I WANT a loader that refuses every definition outside
  the closed v1alpha1 contract, naming the rule SO THAT no unreviewed tool,
  effect, schema, selector, URL or digest mismatch can ever be served.
- AS a tenant (future) I WANT my endpoint isolated from another tenant's
  endpoint in one shared process, including caches SO THAT a shared runtime
  never answers my clients with another tenant's data.
- AS a security reviewer I WANT planted sentinels to prove where data may and
  may not appear SO THAT the redaction rules are tested, not assumed.
- AS an mctl-telegram maintainer I WANT the spike isolated in a nested module
  SO THAT the production `go.mod`, `go.sum`, Dockerfiles and binary are
  unchanged and mcp-go stays at v1.4.0 in production.

## Acceptance criteria (EARS)

Module and build boundary

- THE SYSTEM SHALL live in a new nested Go module at `spike/mcpdecl/` with
  module path `github.com/mctlhq/mctl-telegram/spike/mcpdecl` and its own
  `go.mod` and `go.sum`.
- THE SYSTEM SHALL require exactly `github.com/mark3labs/mcp-go v1.7.0` and
  `github.com/modelcontextprotocol/go-sdk v1.9.0` as its MCP SDKs.
- WHEN the S1a change is applied THE SYSTEM SHALL leave the root `go.mod`,
  root `go.sum`, every `Dockerfile*` and the production build unchanged, and
  SHALL NOT commit a `go.work` file anywhere.
- WHEN CI runs on a pull request THE SYSTEM SHALL run `go vet ./...` and
  `go test -race -count=1 ./...` with `working-directory: spike/mcpdecl`
  inside the `test-core` job, whose result gates the required `test` check,
  following the `test/glovo-poc` steps in `.github/workflows/build.yml`.
- WHEN CI runs on a pull request THE SYSTEM SHALL run the S1a-T10
  process-level network observation in the same `test-core` job with
  `MCPDECL_REQUIRE_NETOBS=1`, so that an unavailable observation fails the
  job instead of passing.

Protocol

- THE SYSTEM SHALL pin MCP protocol version `2025-11-25` for both SDKs.
- WHEN a client sends `initialize` with protocol version `2025-11-25` THE
  SYSTEM SHALL answer with protocol version `2025-11-25` on both SDKs.
- WHILE serving THE SYSTEM SHALL run both SDKs in stateless mode with JSON
  responses, and SHALL neither require nor mint an `Mcp-Session-Id` header.

Contract, decoding and digests

- WHEN loading a definition or snapshot THE SYSTEM SHALL decode it to the JSON
  data model and SHALL refuse anchors, aliases, tags, merge keys, non-string
  keys, duplicate keys, invalid UTF-8, numbers outside I-JSON (RFC 7493)
  limits, and any YAML scalar that does not resolve to a JSON string, number,
  boolean or null.
- WHEN loading THE SYSTEM SHALL refuse any key not in the closed v1alpha1
  schema, at every nesting level.
- WHEN loading THE SYSTEM SHALL compute the content digest as SHA-256 over the
  RFC 8785 (JCS) bytes of the snapshot, the compiler-input digest over the JCS
  bytes of the definition without its `provenance` member, and the revision
  digest over the JCS bytes of the whole definition.
- IF the content digest differs from `spec.content.digest` THEN THE SYSTEM
  SHALL refuse the revision with rule `content_digest_mismatch`.
- IF the compiler-input digest differs from `provenance.compilerInputDigest`
  THEN THE SYSTEM SHALL refuse the revision with rule
  `compiler_input_digest_mismatch`.
- IF the revision digest differs from the expected value in the reviewed route
  table (which lives outside the definition) THEN THE SYSTEM SHALL refuse the
  revision with rule `revision_digest_mismatch`.
- IF a definition names its own revision digest THEN THE SYSTEM SHALL refuse
  it with rule `revision_self_reference`.
- WHEN two fixtures differ only in key order or whitespace THE SYSTEM SHALL
  compute identical digests for them.
- WHEN the normative fixtures are loaded THE SYSTEM SHALL compute exactly the
  six digest values listed in design.md ("Normative fixtures").
- IF a definition contains a duplicate tool id, an `effect` other than `read`,
  a missing `outputSchema`, a schema outside the documented subset (including
  any `$ref`), an unknown selector `op`, an expression-shaped selector string,
  a selector naming a missing collection or field, a `targets` member or any
  other network target, a URL-shaped string outside `spec.endpoint.resource`
  and `spec.endpoint.aliases`, a missing or out-of-range limit, or an
  `onOversize` other than `refuse` THEN THE SYSTEM SHALL refuse it with the
  rule named in design.md, as a separate case each.
- IF any route's definition is refused THEN THE SYSTEM SHALL NOT start: the
  runner constructor returns the typed load error and no listener or handler
  is created.

Routing and pipeline

- THE SYSTEM SHALL serve `catalog-a` and `catalog-b` in one process, each bound
  to one path by a test route table.
- WHILE routing THE SYSTEM SHALL select the endpoint only from the request
  path, and the `Host` header SHALL never select or switch a definition.
- WHEN a request reaches any layer THE SYSTEM SHALL apply, in this order:
  tracing; typed-error recovery; endpoint binding; capped body read; tool
  allowlist; input validation; concurrency; resolver; output validation and
  the response bound.
- WHEN a request targets an unbound route THE SYSTEM SHALL answer HTTP 404
  without reading any body byte and without naming any tool.
- IF a bound endpoint's request body exceeds the smaller of its
  `maxRequestBytes` and the global listener cap THEN THE SYSTEM SHALL answer
  HTTP 413 before JSON parsing, having read at most cap + 1 bytes.
- WHEN `tools/list` is called on a route THE SYSTEM SHALL return exactly that
  definition's tools, with input and output schemas equal to the definition's.
- IF `tools/call` names a tool not declared on that route THEN THE SYSTEM SHALL
  return the SDK's exact "tool not found" error, recorded per SDK in the test.
- IF arguments violate the tool's `inputSchema` THEN THE SYSTEM SHALL return
  `invalid_input` with zero resolver calls.
- IF `maxConcurrentCalls` calls are in flight on an endpoint THEN THE SYSTEM
  SHALL refuse one more call on that endpoint with `quota_exceeded`.
- IF a call exceeds `callTimeout` THEN THE SYSTEM SHALL return `timeout`.
- WHEN `getByKey` finds no item THE SYSTEM SHALL return `not_found`.
- IF a result breaks the tool's `outputSchema` THEN THE SYSTEM SHALL return
  `schema_violation` and no result data.
- IF the UTF-8 bytes of the JSON-RPC `result` member exceed `maxResponseBytes`
  THEN THE SYSTEM SHALL return `response_too_large` and send nothing partial;
  a result of exactly `maxResponseBytes` SHALL pass.
- WHEN `op: list` serves a page THE SYSTEM SHALL return at most
  `maxItemsPerPage` items and an opaque, bounded cursor; IF a cursor is
  tampered with or belongs to another endpoint, revision or tool THEN THE
  SYSTEM SHALL return `invalid_input`.
- WHEN projecting an item THE SYSTEM SHALL copy only fields in the tool's
  `fields` allowlist; a field missing from the item SHALL stay missing and null
  SHALL never be invented.
- WHILE caching resolver results THE SYSTEM SHALL key every entry by tenant,
  endpoint, revision digest, tool id and canonical arguments, so that neither
  endpoint is ever served from the other's entry.
- IF a resolver or handler panics THEN THE SYSTEM SHALL return only
  `internal` with the tool id and correlation id, and SHALL record the panic
  value in no sink.

Telemetry and sinks

- WHILE serving THE SYSTEM SHALL write to logs, spans and metrics only the
  allowlisted metadata: tenant, endpoint, revision, tool (only after the tool
  allowlist accepted it), correlation id, outcome, duration, bounded size and
  count.
- WHILE serving THE SYSTEM SHALL route the logs of both SDKs and of the
  `net/http` server through the same allowlist handler, so that SDK and parser
  free text never reaches a sink.
- WHEN a success response carries a declared result field THE SYSTEM SHALL
  place it only in `structuredContent` and its mirrored text content.

Outbound activity and comparison

- WHILE the S1a test binary runs THE SYSTEM SHALL make zero non-loopback
  connections and zero DNS lookups, observed at the process level with a
  recorded positive control.
- THE SYSTEM SHALL link no model client, checked at build level.
- WHEN the S1a suite completes THE SYSTEM SHALL have recorded, in
  `spike/mcpdecl/RESULTS.md`, the per-SDK outcomes and measurements and the
  cost of the separately routed site handler.

## Out of scope

- Deployment of any kind, any change to the production binary, the root
  module, `go.sum`, Dockerfiles, Helm values or gitops.
- OAuth, protected endpoints, OpenAPI, `targets`, any network target or
  network access, and live content.
- A new repository, a committed `go.work`, and upgrading production mcp-go
  from v1.4.0.
- Choosing the SDK or the long-term runtime (task 5 of #450).
- Changing the existing panic logging in `internal/mcp/record.go`.
- Effects other than `read`, response truncation (MP2c), tenant audit rows
  (MP2a) and the Tenant Revision Store (MP2a).
- Adding the nested module to `.github/dependabot.yml` (the SDK versions are
  pinned on purpose for the comparison).

## Open questions

- The pinned source commit `03f3d75c` was not reachable in this run's
  mctl-gitops checkout (shallow, at `5b3920e`). The restated sections were
  read at `5b3920e`; the reviewer should confirm that the #450 design.md and
  tasks.md sections cited are unchanged between `03f3d75c` and `5b3920e`.
  The six fixture digests were recomputed independently in this run and match
  the issue.
- "The cost of a separately routed site handler" is interpreted as option A
  of #450 (`REUSE_SITE_HANDLERS`): a hand-written handler for catalog A only,
  on its own route, with no definition contract, measured for lines of code,
  dependencies, per-call latency and allocations, and for which S1a controls
  it carries or would have to re-implement. If the owner meant something else,
  only task 9 and RESULTS.md change.
- The design names "a documented JSON Schema subset" but does not enumerate
  it. This proposal fixes the S1a subset in design.md; the owner should
  confirm it is not narrower than S1b needs.
- Limit ranges and the global listener cap (1 MiB) are not specified by #450;
  this proposal fixes them in design.md.
- Whether the GitHub-hosted runner allows `sudo unshare --net` and `strace` is
  not verified in this run. If it does not, S1a-T10's process-level part is
  `NOT_RUN` and the CI step fails by design; task 5 must then not count T10 as
  passed.
- Both SDKs reject a non-localhost `Host` on a loopback connection with 403 by
  default (DNS rebinding protection). S1a-T2's Host case is therefore run in
  both configurations (design.md); the reviewer should confirm that is the
  intended reading.
