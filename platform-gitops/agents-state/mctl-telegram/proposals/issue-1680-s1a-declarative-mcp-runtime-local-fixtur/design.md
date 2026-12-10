# Design: issue-1680-s1a-declarative-mcp-runtime-local-fixtur

## Current state

mctl-telegram (clone at `fe763053`) is a single Go module,
`github.com/mctlhq/mctl-telegram` (`go.mod`, `go 1.26.11`), that pins
`github.com/mark3labs/mcp-go v1.4.0`. Relevant facts read in the clone:

- MCP serving today is imperative. `internal/mcp/record.go:248`
  (`recordToolCall`) wraps every tool handler for audit and metrics; its
  recovery at `record.go:259-272` logs the raw panic value
  (`"panic", fmt.Sprintf("%v", p)`) and a stack. #450's evidence matrix marks
  this as a pattern not to copy; S1a does not change it.
- `internal/glovo/facade/facade.go:106` already uses mcp-go's stateless
  Streamable HTTP (`mcpserver.NewStreamableHTTPServer(srv,
  mcpserver.WithStateLess(true))`).
- `internal/pa/catalog/surface.go` pins tools, schema and description hashes
  per upstream and denies drift: the closest existing analogue of a
  digest-linked definition.
- `github.com/santhosh-tekuri/jsonschema/v6` and `gopkg.in/yaml.v3 v3.0.1` are
  already root dependencies (`go.mod`); OpenTelemetry is at v1.47.0.
- Nested modules already exist: `test/glovo-poc` (module
  `github.com/mctlhq/mctl-telegram/test/glovo-poc`, `go 1.26.0`) and
  `provider/glovo`. `.github/workflows/build.yml:140-157` runs, inside the
  `test-core` job, `go vet ./...` and `go test -race -count=1 ./...` with
  `working-directory` set to each, with the comment that a nested module is
  skipped by the root `go test ./...`. The required `test` check
  (`build.yml:27-44`) is an aggregator that fails unless `test-core` and
  `test-pa` succeeded, so a step in `test-core` is inside the required check.
- `test/glovo-poc/leakcheck/leakcheck.go` is an existing canary recorder
  (sentinel scan over captured bytes), a pattern S1a reuses in its own module.
- No `go.work` exists at the root. `Dockerfile` builds `./cmd/server`,
  `./cmd/login` and `./cmd/canary` from the root module (`COPY . .`, then
  `go build`); a nested module directory in the build context is not part of
  any of those builds.
- `.github/dependabot.yml` lists only `directory: /` entries, so a nested
  module is not bumped automatically.

Source contract (mctlhq/.github#450): read from the mctl-gitops checkout at
`platform-gitops/agents-state/.github/proposals/issue-450-spike-architecture-declarative-mcp-runti/`
(design.md lines 428-580 "MCPServerDefinition (v1alpha1, revised sample)" and
"Digest contract", 756-816 "Redaction, telemetry and tenant audit", 871-905
"Exact minimal next slice: S1a"; tasks.md task 4 and S1a-T1..T10 at lines
74-98 and 217-338). The issue pins mctl-gitops `03f3d75c` with proposal digest
`sha256:bc51423f9f6a9fd099e35718efa2641994587954f5130319542107d4ee4b60b3`.

SDK sources read (downloaded from proxy.golang.org into a scratch module cache,
not built):

- mcp-go v1.7.0 (`h1:CiFxjbX4ePrNlKlvY1aQMYZF7hh3Mt9LWkOrm/kjnqA=`):
  `mcp/version.go:15-33` defines `2026-07-28`, `2025-11-25`, `2025-06-18`,
  `2025-03-26`, `2024-11-05`; `:43` `LATEST_LEGACY_PROTOCOL_VERSION =
  ProtocolVersion20251125` ("the highest version that can be negotiated
  through initialize"); `:100-111` `NegotiateLegacyVersion` returns a valid
  non-modern client version unchanged; `server/server.go:1439-1440` uses it
  for `initialize`. `server/streamable_http.go:49` `WithStateLess`, `:156`
  localhost (DNS rebinding) protection, `:228` `WithStreamableHTTPLogger`;
  `server/logger.go:47` `WithLogger`; `mcp/tools.go:811,815`
  `RawInputSchema`/`RawOutputSchema`; `server/server.go:511` `WithRecovery`.
- go-sdk v1.9.0 (`h1:XVjBrIMg82x7ff2bqwSPgRThLp4TC1lGTX74Ofaie1g=`):
  `mcp/shared.go:51-64` `supportedProtocolVersions` includes `2025-11-25`;
  `:77-95` `negotiatedVersion` returns a supported client version below
  `2026-07-28` unchanged; `mcp/server.go:2405` applies it in `initialize`;
  `mcp/server.go:220` `ServerOptions.SupportedProtocolVersions`, `:97`
  `ServerOptions.Logger`, `:338` raw `AddTool(*Tool, ToolHandler)`;
  `mcp/streamable.go:150-163` `Stateless` (no `Mcp-Session-Id`), `:171`
  `JSONResponse`, `:175` `Logger`, `:191-199` `DisableLocalhostProtection`
  (localhost Host check, 403 by default).

Deployed state checked:

- `platform-gitops/services/labs/mctl-telegram/values.yaml`: production image
  `ghcr.io/mctlhq/mctl-telegram` tag `0.163.0`; S1a changes nothing deployed
  and adds nothing to gitops.
- `platform-gitops/services/labs/mctl-telegram-preview/` exists; not touched.
- mctl MCP tools were not called: S1a has no deployed component, so no
  tenant, hostname or runtime value is asserted beyond the values.yaml above.
- mctl-gitops commit `03f3d75c` could not be resolved in the local checkout
  (`git cat-file` fails; checkout is at `5b3920e`). Recorded under Open
  questions.

## Proposed solution

### Placement and build boundary

New nested module `spike/mcpdecl/`, module path
`github.com/mctlhq/mctl-telegram/spike/mcpdecl`, `go 1.26.0` (as
`test/glovo-poc`; CI builds with Go 1.26.11). `spike/` makes the experimental
status obvious and keeps it out of `test/` (which holds load and PoC harnesses
against the product) and `internal/` (which the root module owns). Direct
requirements are a closed allowlist checked by S1a-T10:

- `github.com/mark3labs/mcp-go v1.7.0`
- `github.com/modelcontextprotocol/go-sdk v1.9.0`
- `gopkg.in/yaml.v3 v3.0.1` (Node API only, for closed decoding)
- `go.opentelemetry.io/otel`, `otel/sdk`, `otel/sdk/metric`, `otel/trace`
  at v1.47.0 (same as root)

JCS (RFC 8785) and the JSON Schema subset validator are written in the module
(both are small and closed; see Alternatives). No root `go.work` is committed;
developers may use a local, ignored one. Root `go.mod`, `go.sum`, every
`Dockerfile*` and the production build are unchanged. Production keeps mcp-go
v1.4.0.

Layout:

```
spike/mcpdecl/
  go.mod, go.sum, README.md, RESULTS.md
  fixtures/catalog-a/{definition.yaml,snapshot.json}
  fixtures/catalog-b/{definition.yaml,snapshot.json}
  canon/        closed YAML/JSON decode to the JSON model, JCS, digests
  schema/       S1a JSON Schema subset: compile (load-time) and validate
  definition/   v1alpha1 types, Load, validator, typed LoadError{Rule,Path}
  resolver/     typed static resolver: list, getByKey, fields, cursor, cache
  core/         transport-neutral call pipeline (steps 5-9), typed outcomes
  telemetry/    allowlist slog handler, OTel tracer/meter setup, correlation id
  runner/       route table -> http.Handler; steps 1-4; SDK selection
  adapter/mcpgo/  mcp-go v1.7.0 binding of core
  adapter/gosdk/  go-sdk v1.9.0 binding of core
  sitehandler/  option A comparison: hand-written catalog-A handler
  netobs/       S1a-T10 trace parser and positive control
  s1a/          S1a-T1..T10, table-driven over both SDKs
  scripts/netobs.sh
  cmd/mcpdecl-local/  local runner binary, listens on 127.0.0.1 only
```

### Normative fixtures (adopted verbatim)

The four fixture files are committed byte for byte as given in issue #1680
(`fixtures/catalog-a/definition.yaml`, `fixtures/catalog-a/snapshot.json`,
`fixtures/catalog-b/definition.yaml`, `fixtures/catalog-b/snapshot.json`). Key
properties restated: `apiVersion: mcpdecl.mctl.ai/v1alpha1`, `kind:
MCPServerDefinition`; A is tenant `fixture-a`, endpoint `catalog-a`, resource
`https://catalog-a.example.test/mcp`, limits `maxRequestBytes: 16384`,
`maxConcurrentCalls: 4`, `callTimeout: 5s`, `maxResponseBytes: 262144`,
`onOversize: refuse`, `maxItemsPerPage: 50`, tools `catalog_list_projects`
(`op: list`, `fields: [name, title, links]`) and `catalog_get_project`
(`op: getByKey`, `key: name`, `arg: name`, `fields: [name, title, summary,
links]`); B is tenant `fixture-b`, endpoint `catalog-b`, limits `16384 / 2 /
5s / 65536 / refuse / 20`, tools `catalog_get_project` (same shape as A) and
`catalog_list_releases` (`collection: releases`, `fields: [version, date]`).
A's `alpha` carries `internalNote`, B's release `1.0.0` carries `notes`; both
are outside every `fields` projection. Both catalogs answer key `alpha`
differently ("Alpha (catalog A)" vs "Alpha (catalog B)").

Digests, recomputed independently in this run (Python, JSON model of the
YAML, sorted keys, compact separators, SHA-256) and equal to the issue:

| Catalog | `spec.content.digest` | `provenance.compilerInputDigest` | Revision digest (route table only) |
|---|---|---|---|
| catalog-a | `sha256:c380028a14cffb32ca5afb1d954b4479843aa13d3fa9b6f4370ff200fbe3c1b2` | `sha256:7935734da8f2d0cd2c674b62843dd094b06570a9e70f327fe63e9cfad73d2017` | `sha256:60b71bca089469eaa89aaaa936e4bccc8a97e004a23a9a4d2d4d793afd4973d0` |
| catalog-b | `sha256:a157744c9597efcc810b41489f98c00a9bc85f7a343c79ee0c1ddf8eb4c67c43` | `sha256:cb9d68f9072f0cc4ef9135dac647a67da6167426901d36fcf8676d19d373e060` | `sha256:74c482aaff6e790f9ded4ade4529609c1b1c4548c442a192c8848853dba7d459` |

The revision digests appear only in `s1a/routes_test.go` (the reviewed test
table) and in this table, never inside a definition.

### Digest contract (binding, restated from #450)

- Canonical bytes. A definition is YAML restricted to the JSON data model: no
  anchors, aliases, tags or merge keys, string keys only, no duplicate keys,
  numbers within I-JSON (RFC 7493) limits. It is decoded to that model and
  serialized with RFC 8785 (JCS). A snapshot is JSON under the same rules.
  Input outside these rules is refused at load, not normalized.
- Revision digest, the trust anchor: SHA-256 over the canonical bytes of the
  whole definition, `provenance` included. Its expected value never comes from
  the artifact: in S1a it is a constant in the reviewed test table.
- Content digest: SHA-256 over the canonical bytes of the snapshot; expected
  value `spec.content.digest`, trusted because the revision digest covers it.
- Compiler-input digest: SHA-256 over the canonical bytes of the definition
  with `provenance` removed; expected value `provenance.compilerInputDigest`.
- A mismatch in any of the three refuses the revision. Key order and
  whitespace never change a digest.

Implementation (`canon/`):

- YAML is parsed with `yaml.v3` into `yaml.Node` and walked; the decoder never
  uses `yaml.Unmarshal` into Go values. It refuses `AliasNode`, a non-empty
  `Anchor`, any explicit tag, `<<` keys, non-string keys, duplicate keys in one
  mapping, and multi-document input. Plain scalars resolve with YAML 1.2 core
  rules to string, int, float, bool or null; a scalar resolving to any other
  tag (`!!timestamp`, `!!binary`) is refused (`non_json_yaml`).
- JSON is parsed with a `json.Decoder` token walk that refuses duplicate keys,
  trailing data and invalid UTF-8.
- Numbers: integers and floats must be finite and within IEEE-754 double;
  integers beyond +/-(2^53 - 1) are refused (`number_out_of_range`).
- JCS: keys sorted by UTF-16 code units, strings escaped per RFC 8785 section
  3.2.2.2, numbers in ECMAScript `Number.prototype.toString` form (shortest
  round-trip digits from `strconv.FormatFloat(f, 'e', -1, 64)`, laid out per
  ECMA-262 7.1.12.1). Checked against the RFC 8785 appendix vectors and the
  six normative digests.

### Closed v1alpha1 schema and validator (`definition/`)

Allowed keys (any other key at any level: `unknown_key`):

- top: `apiVersion` (= `mcpdecl.mctl.ai/v1alpha1`), `kind`
  (= `MCPServerDefinition`), `metadata`, `spec`, `provenance`
- `metadata`: `tenant`, `endpoint` (each `^[a-z0-9][a-z0-9-]{0,62}$`)
- `spec`: `endpoint`, `auth`, `content`, `limits`, `tools`
- `spec.endpoint`: `resource` (absolute `https` URL, identifier only, never
  dereferenced), `aliases` (list of such URLs)
- `spec.auth`: `mode` (only `anonymous` in S1a)
- `spec.content`: `snapshot` (a bare file name in the definition's directory:
  no `/`, no `..`), `digest`, `approvedBy`, `sourceRef` (relative path)
- `spec.limits`: all six required (`limit_missing`), ranges
  (`limit_out_of_range`): `maxRequestBytes` 256..1048576,
  `maxConcurrentCalls` 1..64, `callTimeout` matching `^[1-9][0-9]*(ms|s)$`
  within 100ms..30s, `maxResponseBytes` 1024..1048576, `maxItemsPerPage`
  1..100; `onOversize` must be `refuse` (`on_oversize_not_refuse`)
- `spec.tools[]`: `id` (`^[a-z][a-z0-9_]{0,63}$`, unique:
  `duplicate_tool_id`), `effect` (must be `read`: `effect_not_read`),
  `description`, `inputSchema`, `outputSchema` (required:
  `output_schema_missing`), `source`
- `source`: `kind` (only `static`), `collection`, `op` (`list` or
  `getByKey`, else `selector_unknown_op`), `fields`, and for `getByKey` also
  `key` and `arg`
- `provenance`: `compiler`, `compilerInputDigest`, `reviewedIn`

Further rules, each a separate named refusal:

- `network_target`: a `targets` member (the MP2b key) anywhere under `spec`,
  or a `source.kind` other than `static`. Checked before `unknown_key` so the
  error names the specific rule.
- `fetchable_url`: any string value with a URI scheme
  (`^[A-Za-z][A-Za-z0-9+.-]*:`) except `spec.endpoint.resource` and
  `spec.endpoint.aliases[*]`, which are identifiers and are accepted.
- `selector_expression`: `collection`, `key`, `arg` or a `fields` entry that
  is not a plain identifier `^[A-Za-z_][A-Za-z0-9_]{0,63}$` (so `$.projects`,
  `projects[0]`, `{{ name }}`, `a.b` are refused). There is no expression
  language.
- `selector_missing_collection`: `collection` is not a top-level array of
  objects in the snapshot.
- `selector_missing_field`: a `fields` entry or `key` that is not a declared
  property of the output schema (the item schema for `list`, the top schema
  for `getByKey`) or that occurs in no item of the collection; for
  `getByKey`, `key` must be a string in every item and unique, and `arg` must
  be a required string property of `inputSchema`; for `list`, `inputSchema`
  may declare only `cursor` and the output schema must declare `items`
  (array) and optional `nextCursor`.
- `revision_self_reference`: any key named `revision` or `revisionDigest`
  anywhere, or any string equal to the expected revision digest of the route.
  Checked before `unknown_key`.
- digest rules, checked last, after structure is valid:
  `content_digest_mismatch`, `compiler_input_digest_mismatch`,
  `revision_digest_mismatch`.

`definition.Load(dir string, expectedRevision string) (*Revision, error)`
returns `*LoadError{Rule, Path}`; `Path` is a JSON pointer, never a value. A
`Revision` is immutable: tenant, endpoint, revision digest, limits, compiled
tools, snapshot collections.

### JSON Schema subset (`schema/`)

The S1a "documented subset" is fixed here:

- keywords: `type` (`object`, `array`, `string`, `integer`, `number`,
  `boolean`), `properties`, `required`, `additionalProperties` (must be
  present and `false` on every object), `items` (one schema), `maxItems`,
  `minItems`, `maxLength`, `minLength`, `pattern`, `enum` (strings only),
  `minimum`, `maximum`, `description`.
- every `string` has `maxLength` or `pattern` or `enum`; every `array` has
  `maxItems`; so every accepted value is bounded.
- `pattern` must compile as Go RE2 and be anchored (`^...$`).
- anything else is `schema_outside_subset`, explicitly including `$ref`
  (local or remote), `$id`, `$schema`, `$defs`, `allOf`, `anyOf`, `oneOf`,
  `not`, `if`, `format`, `patternProperties`, `additionalProperties: true` or
  as a schema, and boolean schemas.

Validation returns only a JSON pointer and a keyword name, never the value.
The same compiled schema validates input (step 6) and output (step 9). The
schemas returned by `tools/list` are the definition's schemas as decoded (JSON
model), so S1a-T1 compares them for JSON equality.

### Typed static resolver (`resolver/`)

- `list`: returns the projected items of `collection`, in snapshot order, in
  pages of `min(maxItemsPerPage, outputSchema.items.maxItems)`.
- `getByKey`: exact string comparison of `item[key]` with `args[arg]`; no
  match returns `not_found`.
- Projection copies only `fields`; a missing field stays missing; null is never
  invented.
- Cursor: base64url of `offset (uvarint) || HMAC-SHA256(k, tenant | endpoint |
  revision | tool | offset)[:16]` with a per-process random key `k`; at most
  32 characters (within the schema's 128). Decode failure, MAC mismatch or an
  offset beyond the collection returns `invalid_input`. A cursor of another
  endpoint, revision or tool fails the MAC.
- Cache: in-process map keyed by `(tenant, endpoint, revisionDigest, toolID,
  JCS(args))`, so identical tool id and argument on A and B are different
  keys (S1a-T3). A `Resolver` interface lets tests inject counting, barrier,
  panicking and schema-breaking resolvers.

### Pipeline (binding order, restated from #450)

1. Tracing, the outermost layer (`runner/`): starts the span, mints a
   128-bit random correlation id, records outcome and duration at the end.
2. Typed-error recovery (`runner/`): recovers any panic below, answers the
   typed `internal` with the correlation id, and records only the outcome. The
   panic value is discarded, never formatted. `mcp-go`'s `WithRecovery` is not
   used, because it puts the panic text in the error.
3. Endpoint binding from the request line and headers only: exact match of
   `r.URL.Path` against the route table. Unbound route: 404 with a fixed body
   `{"error":"not_found"}` before `r.Body` is touched. `Host` is never read
   for selection.
4. Capped body read for a bound endpoint: `cap = min(maxRequestBytes,
   globalListenerCap)` with `globalListenerCap = 1 MiB` (configurable down in
   tests). Read through a counting `io.LimitReader(cap+1)`; if more than `cap`
   bytes: 413 `{"error":"request_too_large"}` before any JSON parsing. The
   buffered body is then handed to the SDK handler.
5. Tool allowlist: the SDK dispatches `tools/call` only to tools registered
   from the definition; any other name yields the SDK's own "tool not found"
   JSON-RPC error (recorded verbatim per SDK in S1a-T2). Only after this step
   may the tool id appear in telemetry; before it the label is `unknown`.
6. Input validation against the compiled `inputSchema`: `invalid_input`, zero
   resolver calls. Both SDKs' own input validation is bypassed by registering
   raw schemas (mcp-go `RawInputSchema`, go-sdk raw `AddTool` with
   `json.RawMessage` schemas), so the outcome is the same on both.
7. Concurrency: per-revision semaphore of `maxConcurrentCalls`, non-blocking
   acquire; full -> `quota_exceeded`. `context.WithTimeout(callTimeout)` wraps
   steps 8-9; expiry -> `timeout`.
8. Resolver.
9. Output validation against `outputSchema` (`schema_violation` on failure, no
   data returned), then the response bound: the adapter builds the SDK's
   `CallToolResult` (one text content item carrying the compact JSON of
   `structuredContent`, plus `structuredContent`; no `_meta`), marshals it with
   the SDK's own JSON encoding, and refuses with `response_too_large` if those
   bytes exceed `maxResponseBytes`. S1a-T6 checks these bytes equal the
   `result` member captured on the wire.

Typed outcomes (closed set, from #450): `ok`, `invalid_input`, `not_found`,
`quota_exceeded`, `timeout`, `response_too_large`, `schema_violation`,
`internal` are produced in S1a; `unauthorized`, `forbidden`, `upstream_error`,
`egress_denied` are reserved. Tool-level outcomes are returned as a
`CallToolResult` with `isError: true`, no `structuredContent`, and one text
item `{"error":"<outcome>","tool":"<id>","correlationId":"<id>"}` (the tool id
only when it passed step 5). HTTP-level outcomes (404, 413, `internal` before
the SDK) use the same body shape without `tool`.

### Runner and SDK adapters

`runner.New(routes []Route, opts Options) (http.Handler, error)` with
`Route{Path, Dir, ExpectedRevision}` and `Options{SDK: "mcp-go"|"go-sdk",
GlobalListenerCap, Telemetry, ResolverFactory}`. It loads every route first;
any `LoadError` is returned and no handler exists (the "process does not
start" condition). Then per route it builds one SDK server bound to that
revision:

- mcp-go v1.7.0: `server.NewMCPServer` with `WithLogger(allowlistLogger)`,
  tools added with `RawInputSchema`/`RawOutputSchema`;
  `NewStreamableHTTPServer(..., WithStateLess(true),
  WithStreamableHTTPLogger(allowlistLogger))`.
- go-sdk v1.9.0: `mcp.NewServer(impl, &ServerOptions{Logger: allowlistLogger,
  SupportedProtocolVersions: []string{"2025-11-25"}})`, raw `AddTool`;
  `NewStreamableHTTPHandler(func(*http.Request) *Server { return bound },
  &StreamableHTTPOptions{Stateless: true, JSONResponse: true, Logger:
  allowlistLogger})`.

Pinned protocol version: `2025-11-25`. It is the last revision with the
`initialize` handshake that S1a-T1 tests (mcp-go `mcp/version.go:21-23,43`;
the later `2026-07-28` removes `initialize`), and both SDKs negotiate it by
returning the client's version unchanged (mcp-go `mcp/version.go:100-111` via
`server/server.go:1439-1440`; go-sdk `mcp/shared.go:51-64,77-95` via
`mcp/server.go:2405`). mcp-go offers no server-side version allowlist for
`initialize`, so S1a-T1 also records what each SDK answers for an
unsupported client version, as evidence for task 5.

DNS rebinding protection: both SDKs answer 403 to a non-localhost `Host` on a
loopback connection by default (mcp-go `streamable_http.go:156`, go-sdk
`streamable.go:191-199`). The protection stays on by default. S1a-T2's Host
case runs twice: (a) defaults, where route A with `Host:
catalog-b.example.test` is refused 403 with no tool names; (b) protection
relaxed (go-sdk `DisableLocalhostProtection: true`, mcp-go `WithAllowedHosts`
with both fixture hosts), where route A with that Host lists exactly A's
tools. Selection by path happens in step 3, before either SDK sees the
request, in both cases.

`net/http.Server.ErrorLog` and both SDK loggers write through the allowlist
handler.

### Telemetry and sinks (`telemetry/`)

- Logs: `slog` with an allowlist handler. It keeps the level, a fixed event
  name chosen by S1a code, and only the attributes `tenant`, `endpoint`,
  `revision`, `tool`, `correlation_id`, `outcome`, `duration_ms`, `bytes`,
  `count`. Records from SDK and `net/http` loggers keep only the level and the
  source tag `sdk` or `http`; their message and attributes are dropped,
  because they may quote request bytes.
- Spans: OTel SDK tracer with the same attribute allowlist (enforced by a
  span processor that drops other attributes); no events, no status
  description text.
- Metrics: OTel SDK meter, counter `mcpdecl.calls{tenant,endpoint,tool,outcome}`
  and histogram `mcpdecl.duration`; `tool` is `unknown` before step 5.
- Tests attach in-memory sinks (a log buffer, `tracetest.SpanRecorder`, a
  `metric.ManualReader`) and a canary recorder in the style of
  `test/glovo-poc/leakcheck`.

Where S1a-T8 plants its forbidden values (each a test-only variant of the
normative fixtures, with digests recomputed in the test, never replacing the
normative values):

- a sentinel in a snapshot field outside the tool's `fields` projection, as
  `internalNote` on `alpha` in catalog A, an item otherwise returned by
  `catalog_get_project` and `catalog_list_projects`: absent from the complete
  response bytes (every `content` item, `structuredContent`, `_meta` and the
  envelope) and from every sink;
- a sentinel in a declared, schema-valid result field (`summary` of `alpha`):
  present only in `structuredContent` and the mirrored text content of the
  success response, and in no log, span or metric;
- a sentinel inside a resolver panic value: only `internal` with the tool id
  and correlation id is returned, and the sentinel is in no sink;
- a sentinel in a malformed request that the SDK or HTTP parser rejects
  (invalid JSON, an unknown method, an unknown tool name, a bad header): in no
  log, span or metric.

### No outbound activity (S1a-T10)

- The runtime takes no dialer, HTTP client or resolver. As a second layer the
  test process replaces `http.DefaultTransport` and `net.DefaultResolver.Dial`
  with counting refusers and asserts zero.
- Process level: `scripts/netobs.sh` builds the test binary (`go test -c`),
  then runs it under `sudo unshare --net` (only `lo` up) and `strace -f -e
  trace=connect,sendto,sendmsg` with `GODEBUG=netdns=go`. It runs twice: the
  positive control (`-test.run TestNetobsPositiveControl` with
  `MCPDECL_POSITIVE_CONTROL=1`, which dials `192.0.2.1:443` and looks up
  `control.example.invalid`) and the full S1a suite. `go run ./netobs/cmd/check`
  then asserts the control trace contains the non-loopback connect and a
  port-53 send, and the suite trace contains no connect, sendto or sendmsg to a
  non-loopback address and none to port 53 on any address. If the namespace
  or trace cannot be created the script prints `NOT_RUN` and exits 0, or exits
  1 when `MCPDECL_REQUIRE_NETOBS=1` (set in CI).
- Build level: a test runs `go list -deps -test ./...` and fails if any import
  path matches the model-client denylist (`github.com/anthropics/`,
  `github.com/openai/`, `github.com/sashabaranov/go-openai`,
  `google.golang.org/genai`, `github.com/google/generative-ai-go`,
  `github.com/tmc/langchaingo`, `github.com/ollama/`), and if `go.mod`'s direct
  requirements differ from the allowlist above. MCP sampling APIs in the SDKs
  are never called.

### Separately routed site handler (comparison)

`sitehandler/` is option A of #450: a hand-written handler for catalog A only,
on its own route, using mcp-go v1.7.0 with two tools coded directly (no
definition, no loader, no digests). It is measured, not shipped: lines of
code, direct dependencies, `BenchmarkCall` latency and allocations against
the contract runner on both SDKs, and a checklist of which S1a controls
(allowlist, input and output validation, limits, concurrency, typed errors,
sink allowlist, cache keying) it carries or would have to re-implement per
site. S1a-T1 and S1a-T8 are run against it as evidence; failures there are
recorded, not fixed. Results go to `RESULTS.md`, together with per-SDK
outcomes for every S1a test, exact per-SDK error envelopes, and benchmark
numbers. Task 5 of #450 reads `RESULTS.md`; S1a chooses nothing.

### CI

In `.github/workflows/build.yml`, job `test-core`, after the
`provider/glovo` steps, add steps in the existing pattern:

- `Vet mcpdecl spike nested module`: `working-directory: spike/mcpdecl`,
  `go vet ./...`
- `Test mcpdecl spike nested module with race detector`: same directory,
  `go test -race -count=1 ./...`
- `mcpdecl S1a-T10 network observation`: same directory,
  `MCPDECL_REQUIRE_NETOBS=1`, `sudo apt-get install -y strace` if missing,
  then `scripts/netobs.sh`.

`test-core` gates the required `test` aggregator, so these run inside the
required check. No new job, no change to `govulncheck`, `cross-build` or the
Dockerfiles.

## Alternatives

1. **Use `santhosh-tekuri/jsonschema/v6` (already a root dependency) for
   schemas.** It is a full validator; S1a would still need its own pass to
   refuse everything outside the subset, and its error messages quote
   instance values, which the sink rule forbids. A closed, hand-written subset
   validator is a few hundred lines, cannot load remote `$ref` by
   construction, and reports only pointers. Dropped for S1a; MP2b may revisit.
2. **Use an external JCS library (for example `github.com/gowebpki/jcs`).**
   Adds a dependency for about 150 lines whose correctness is proven anyway by
   the RFC vectors and the six normative digests. Dropped to keep the
   dependency allowlist minimal; the choice is recorded in `RESULTS.md`.
3. **Place S1a in the root module under `internal/mcpdecl/`.** Would bump
   mcp-go in production or force two versions in one module, and change root
   `go.mod`/`go.sum`, which the owner forbade. Dropped.
4. **One SDK server serving both catalogs with the `Host` header or a request
   header selecting the definition.** Contradicts the binding rule that the
   `Host` header never selects and that binding comes from the route. Dropped.
5. **Put the network observation inside `go test` itself.** Requires root
   inside the test process and would make the `-race` step privileged. Kept as
   a separate CI step with an explicit `NOT_RUN` outcome locally.

## Platform impact

- Migrations: none. No database, schema, Helm or gitops change.
- Backward compatibility: none affected. The root module, its `go.sum`, the
  Dockerfiles, the production binary and mcp-go v1.4.0 are unchanged; a
  nested module is invisible to the root `go build`/`go test ./...`.
- Resources: CI time in `test-core` grows by the spike's vet, race tests and
  the netobs step (estimate under 3 minutes); nothing runs in the cluster.
- Risks and mitigations:
  - An SDK logs request bytes on parse failure: SDK loggers pass through the
    allowlist handler that drops their message and attributes; S1a-T8 proves
    it.
  - An SDK behaves differently from the restated contract (for example error
    envelopes, version negotiation): recorded per SDK in `RESULTS.md` as task 5
    evidence; S1a does not patch the SDK.
  - The hosted runner cannot create a network namespace or run `strace`:
    the CI step fails (not silently passes); fallback is recorded under Open
    questions.
  - Dependency drift: versions are pinned in the nested `go.mod`; the module
    is deliberately not added to Dependabot.
  - Fixture or contract drift from #450: the normative digests are asserted in
    tests, so any byte change to a fixture fails CI.
  - Accidental production linkage: nothing in the root module imports
    `spike/mcpdecl`; a reviewer check plus the separate `go.mod` prevent it.

## Open questions

- mctl-gitops `03f3d75c` was not resolvable locally; sections were read at
  `5b3920e`. Confirm no drift in the cited #450 sections.
- Interpretation of "the cost of a separately routed site handler" (option A
  hand-written handler, see above).
- The S1a JSON Schema subset, limit ranges and the 1 MiB global listener cap
  are fixed by this proposal, not by #450.
- Whether GitHub-hosted runners permit `sudo unshare --net` plus `strace`.
- The two-configuration reading of S1a-T2's Host case, given both SDKs' default
  DNS rebinding protection.
