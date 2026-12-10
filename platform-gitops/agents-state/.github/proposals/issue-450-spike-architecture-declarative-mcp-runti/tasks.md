# Tasks: issue-450-spike-architecture-declarative-mcp-runti

This proposal is research only and stops at `proposed`. It has no implementer
work. Every task below is one of three things:

- a review;
- an owner decision;
- a future slice. A future slice needs its own implementation proposal in the
  chosen host repository and a separate owner GO.

Approving this proposal's DevLoop grant is not an architecture decision. It
dispatches an implementer that has nothing to implement: the implementer
declined with `refused-scope` on 2026-12-06. No follow-up issues are created
automatically.

These approvals stay separate, and none implies another:

1. An independent review of the exact revision. It becomes a formal receipt
   only once a receipt path for proposal subjects exists (mctl-api#1229).
2. The owner's architecture decision, recorded on #450.
3. The DevLoop grant for this proposal.
4. A GO for each slice, given on that slice's own proposal.
5. Release and deploy approval for anything that ships.

Neighbouring gates also stay independent:

- mctl-agents#1169 is conditional, and only for Forgejo placement.
- #430 App Builder and #412 identity keep their own gates.
- First revenue does not depend on this work.
- #236 D6 and line I (I1-I5) stay paused.
- mctl-api#805 and #1062 (I0) are dependencies of the protected stage.

- [x] 1. Independent review of this revision — closed 2026-12-07 as
  `PASS_WITH_NOTES` by owner decision (https://github.com/mctlhq/.github/issues/450#issuecomment-7474937060): the fifth amendment fixed the
  narrow re-check's three regressions, and its two S1a notes are task 4 DoD
  items. DoD:
  - Earlier reviews apply only to their own revision:
    - the 2026-12-06 Codex and Antigravity review to mctl-gitops `9cefa57c`,
      digest `sha256:5f59c7f7...`;
    - the 2026-12-07 task 1 review to `5f38d153`, digest `sha256:25e8b721...`
      (CHANGES_REQUESTED, answered by the second amendment).

    This revision also folds in the task 3 decisions.

    This revision needs its own review on its exact commit and content digest.
  - The reviewer confirms that each P1 and P2 finding of both earlier reviews
    is addressed in the text, or justified.
  - The reviewer re-checks the evidence-matrix rows marked `CORRECTED` and the
    rows added on 2026-12-07. Every `NOT_RUN` and `not observed` tag is kept.
  - The review accepts or revises the stage sequence, the contract and the
    egress and identity design. It does not select the SDK or the repository
    (task 5).
  - The result is recorded on #450 with the gitops commit and the digest.
- [x] 2. External comparison (no dependency; documentation only) — done
  2026-12-07 (https://github.com/mctlhq/.github/issues/450#issuecomment-7484140512): the table is corrected from primary sources, and the
  MP2b subset is tightened. DoD:
  - The table in design.md ("External comparison") is confirmed or corrected
    from primary documentation. The rows marked "reviewer" are re-read.
  - The MP2b subset is confirmed against it.
  - No API call, account or trial is used.
- [x] 3. Owner decisions that need no benchmark — done 2026-12-07, recorded on #450 (https://github.com/mctlhq/.github/issues/450#issuecomment-7468280168):
  - S1a host: mctlhq/mctl-telegram, as a nested Go module (the SDK is still
    task 5);
  - the portfolio endpoint is mctlhq/portfolio#231 (a Cloudflare Worker), so
    S1b drops it;
  - the product catalog uses its own path on `mctl.ai`, not `mctl.ai/mcp`, and
    the legacy README link moves to `api.mctl.ai/mcp` in S1b;
  - S1b tenant: `admins`;
  - product-catalog content from #349, signed off by digest at the S1b GO;
  - this proposal's DevLoop stays open until S1a has its own proposal: the
    proposal is not closed or archived, and `.status.yaml` stays
    `needs-triage` with its older approval. The DevLoop workflow run itself
    has finished, and no new grant is requested.
- [x] 4. S1a local fixtures (depends on 1, 3 and a separate owner GO; its own implementation proposal in mctl-telegram, as a nested Go module) — done
  2026-12-07 (https://github.com/mctlhq/.github/issues/450#issuecomment-7492123726): mctlhq/mctl-telegram#1681 merged, results in
  `spike/mcpdecl/RESULTS.md`; deferred P3s recorded on #450 as input for task 5 and MP2a. DoD:
  - The `MCPServerDefinition` v1alpha1 schema, with a loader and validator.
    The validator checks the three digests of design.md ("Digest
    contract"), the tool allowlist,
    `effect: read`, the input and output JSON Schema subset, and the selector
    closure.
  - The typed static resolver: `list` and `getByKey` with a `fields`
    allowlist, and no expression language.
  - A local runner. It serves two disjoint fixture catalogs in one process,
    bound by a test route table, with one or two tools each.
  - The middleware order from design.md ("Exact minimal next slice").
  - The same fixtures, against one pinned MCP protocol version, run on mcp-go
    v1.7.0 and on the official Go SDK v1.9.0. Task 5 chooses the SDK. The
    cost of a separately routed site handler is recorded for comparison.
  - Tests S1a-T1..T10 pass locally.
  - Carried from task 1 (notes): the S1a proposal supplies a complete
    synthetic definition and snapshot with computed digest values, and states
    where S1a-T8 plants its forbidden values: non-projected snapshot fields
    and every secondary part of a success response (mirrored text content,
    `_meta`).
  - The nested module has its own test invocation in CI, run from the
    module's directory. No root `go.work` is committed, and the service's
    `go.mod`, `go.sum` and production build are unchanged in the S1a diff.
  - Nothing is deployed. No OAuth, OpenAPI, network access, live content or
    new repository.
- [ ] 5. Owner decisions after S1a (depends on 2 and 4, recorded on #450) — DoD:
  - the Go MCP SDK;
  - whether a shared Go package is extracted, which needs a second real Go
    consumer;
  - the MP2a core repository, conditional on mctl-agents#1169 if Forgejo is
    chosen;
  - the decision label (`SHARED_SDK`, `BOUNDED_TARGET_RUNTIME`,
    `REUSE_SITE_HANDLERS` or `DEFER`), confirmed or changed against the
    criteria in design.md.
- [ ] 6. S1b product-catalog preview, then publication (depends on 3, 4 and the SDK decision of 5; each step needs its own owner GO) — DoD:
  - Preview:
    - tenant `admins`, live Service quota checked first; a quota change is
      its own PR;
    - the #349 snapshot signed off by digest first, because the preview route
      on the site host is publicly reachable;
    - the expected revision digest, which pins that snapshot, set in the
      release's gitops values apart from the definition file and reviewed in
      that PR;
    - one base-service release, with the definition and snapshot in
      `configMaps`;
    - an `extraIngresses` path on the `mctl.ai` host, chosen here, other than
      `/mcp`;
    - the image pinned by digest;
    - before the route is attached, the served digest equals the signed-off
      one, checked over the in-cluster Service URL;
    - the mctl-web release unchanged;
    - rollback by git revert verified;
    - TLS secret reuse verified.
  - Publication:
    - the owner's publication GO;
    - the live route serves exactly the approved digest;
    - the archived mctl-mcp README link changed to `https://api.mctl.ai/mcp`
      (unarchive, one-line PR, archive again).
  - The portfolio endpoint is out of scope: mctlhq/portfolio#231.
- [ ] 7. MP2a shared tenant core and controlled egress (depends on 5 and a separate owner GO) — DoD:
  - Tenant Revision Store: immutable content-addressed revisions, CAS on the
    active pointer, publish/rollback/delete audit in the same transaction, a
    notification hint plus authoritative reconciliation, and fail-closed
    beyond the staleness bound.
  - Trusted route binding to the canonical tenant, endpoint and revision, with
    explicit aliases.
  - Tenant-keyed caches, per-tenant quotas and concurrency bounds.
  - Typed, redacted tenant audit.
  - A platform-owned namespace with default-deny ingress and egress
    NetworkPolicies from the bootstrap chart, plus a guarded egress proxy. The
    address classes are those of design.md ("Controlled egress").
  - Only the ingress controller reaches the MCP port, or an authenticated
    route assertion is verified on the ingress-to-pod hop.
  - The proxy attributes every request to its tenant, endpoint and target by
    a verified mechanism, and enforces that tenant's own allowlist and the
    asserted target.
  - The shared runtime has no route to Vault.
  - The `networkTargetsEnabled` runtime flag in gitops defaults to `false`,
    and follows the enable and disable order of design.md ("Controlled
    egress", step 5).
  - The chosen proxy is shown to do post-resolution refusal and address
    pinning. If it reuses mctl-telegram's `netsafe`, a wrapper refuses the
    whole DNS answer when any address in it is refused (design.md,
    "Controlled egress", step 2).
  - A test-only network-target adapter, absent from the production binary,
    gives the flag a positive control. The disable check covers terminating
    replicas that still have calls in flight.
  - The bypass proof runs from a probe pod with the runtime's labels and
    ServiceAccount, with a reachable positive control for each destination
    class.
  - Tests MP2a-T1..T13 pass, including the network-bypass proof in both
    directions.
  - Two synthetic tenants only. No external users, and no network target
    adapter in the production binary; the test-only adapter above exists only
    in test builds.
- [ ] 8. MP2b OpenAPI subset and HTTP action adapters (depends on 7 accepted with its egress gate, on 2, and on owner GO) — DoD:
  - The compile step lowers the documented subset and refuses everything else
    with a named reason.
  - One dispatcher and one egress path serve both adapters.
  - Synthetic OpenAPI 3.x fixtures with at least two allowlisted
    `operationId`s.
  - Tests MP2b-T1..T9 pass. No live upstream is used.
- [ ] 9. MP2c deterministic response shaping (depends on 8 and owner GO) — DoD:
  - projection, rename and filter;
  - array limits;
  - pagination and explicit truncation;
  - `outputSchema` validation;
  - safe error normalization.

  Tests MP2c-T1..T3 pass.
- [ ] 10. MP3a protected endpoints and service credentials (depends on 7 for inbound authorization, on 8 for credentialed network targets, on the grant-check mechanism and registry entries agreed with mctl-api, and on owner GO) — DoD:
  - RFC 9728 metadata per canonical resource, naming the MCTL authorization
    server.
  - Exact audience binding.
  - The per-call checks of design.md ("Identity and credentials"), with scope
    and grant status from the agreed authoritative source, not from the
    token alone, bound to the grant that issued the token.
  - JWKS and grant checks over the in-cluster Service URL.
  - Vault service-credential references scoped to tenant, endpoint and target,
    with rotation and revocation.
  - One credential isolation mechanism is accepted, from design.md: per-tenant
    credentialed workers, or a credential-injecting broker. The shared
    runtime's identity reads no tenant credential.
  - Tests MP3a-T1..T9 pass against a local authorization-server fixture.
- [ ] 11. MP3b per-user delegated downstream OAuth (depends on 10 proven and owner GO) — DoD:
  - Token custody, refresh and revocation, consent, and user/tenant/resource
    binding are designed and tested.
  - There are no shared grants.
- [ ] 12. MP4 closed external pilot (depends on 7-10 and an owner GO with a tenant and cost cap) — DoD:
  - The #451 MP4 criteria: create, validate, test-preview, publish, version,
    rollback and delete through a governed control API, UI or CLI.
  - A tenant-scoped debug console.
  - The custom-domain choice evaluated, with verified ownership and takeover
    safety.
  - Quotas, usage and a support runbook.
  - No customer GitOps access.
- [ ] 13. MP5 scale, hardening and measured TCO (depends on 12) — DoD:
  - The #451 MP5 criteria: fair scheduling, circuit breakers, autoscaling,
    kill switches, rolling upgrades and rollback.
  - Synthetic 10/100/1000-endpoint benchmarks with measured CPU, memory,
    latency percentiles, errors and per-endpoint cost.
  - SLO and cost ceilings only after evidence and a separate approval.

## Tests

This is a future acceptance plan. None of these tests is executed by this
proposal; all are `NOT_RUN`.

Oracle and stop conditions:

- **Protocol.** Exact JSON-RPC envelopes and errors against one pinned MCP
  protocol version, the one the chosen SDK negotiates, recorded in the test.
- **Upstream.** Exact upstream HTTP requests, recorded by local fixture
  servers.
- **Observation.** Outbound activity is observed for the whole process at
  the operating-system level, not only through injected clients. The S1a
  test binary runs in a network namespace with loopback only, and a syscall
  trace (`connect`, `sendto`, `sendmsg`) or a packet capture on every
  interface records any attempt. A positive control in the same harness, a
  deliberate dial to a non-loopback address and one DNS lookup, must be
  recorded, or the observation is not trusted. Where the runner cannot
  create the namespace or the trace, the check is `NOT_RUN`, not passed.
  Counting dialers and resolvers stay as a second layer, so "no call" is
  asserted, not assumed. From MP2a, proxy and network logs add to this.
- **Fixtures.** Local only. Tests that need no cluster policy use in-process
  fixtures. Tests of NetworkPolicy, the proxy and the bypass proof (MP2a-T1,
  MP2a-T11..T13) use synthetic fixture services in a dedicated test
  namespace. There are no real users, live targets, OAuth providers or
  production calls.
- **Stop condition.** The run fails immediately on any of these:
  - an unexpected outbound request;
  - a model call;
  - a planted sentinel appearing where design.md ("Redaction, telemetry and
    tenant audit") forbids it.

  A declared result field in a successful response is expected data, not a
  leak.

### S1a

- [ ] S1a-T1. Basic protocol:
  - `initialize` returns the pinned protocol version.
  - `tools/list` returns exactly the declared tools. Their input and output
    schemas equal the definition's.
  - `tools/call` returns `structuredContent` equal to the expected fixture
    JSON.
  - No `Mcp-Session-Id` is required or minted.
- [ ] S1a-T2. Endpoint separation:
  - Two definitions are served in one process. Route A lists only A's tools.
  - B's tool called on route A returns the exact "tool not found" error.
  - An unbound route returns HTTP 404 with no tool names.
  - A `Host` header naming B on route A does not switch the definition.
- [ ] S1a-T3. Same-key cache isolation in the shared process. A and B share a
  tool id and argument value, and their answers differ. A counting resolver
  shows exactly one resolution per endpoint. Neither endpoint is ever served
  from the other's cache entry.
- [ ] S1a-T4. The loader refuses each of these as a separate case, the
  process does not start, and the error names the rule:
  - an unknown key, at the top level and nested;
  - a duplicate key in the same object;
  - a duplicate tool id;
  - an `effect` other than `read`;
  - a schema outside the subset, including a remote `$ref`;
  - an unknown selector `op`, and an expression-shaped selector string;
  - a selector naming a missing collection or field;
  - a missing `outputSchema`;
  - a network target, or a URL in any field that the runtime could fetch. The
    canonical `resource` and the alias identifiers are URLs by design; they
    are identifiers only, are never dereferenced, and are accepted;
  - a missing or out-of-range limit, and an `onOversize` other than `refuse`;
  - each digest of design.md ("Digest contract") as its own case: a
    snapshot whose content digest differs from `spec.content.digest`; a
    revision digest that differs from the expected value in the reviewed test
    table, which lives outside the definition; a
    `provenance.compilerInputDigest` that differs from the recomputed
    compiler-input digest; and a definition that names its own revision
    digest.

  The digest is computed over the canonical bytes defined in design.md. A
  fixture that differs only in key order or whitespace has the same digest.
- [ ] S1a-T5. Invalid input returns `invalid_input` with zero resolver calls:
  - a wrong type;
  - an unknown property;
  - an over-long string;
  - a pattern violation.

  An unbound route is answered 404 before any body is read, whatever the
  body size: a counting body reader records zero bytes read. For a bound
  endpoint, a body over the smaller of its `maxRequestBytes` and the global
  listener cap gets HTTP 413 before JSON parsing, and the reader records at
  most cap + 1 bytes.
- [ ] S1a-T6. Response size and pagination:
  - `maxResponseBytes` counts the UTF-8 bytes of the JSON-RPC `result`
    member as the transport writes it: `content`, `structuredContent` and
    `_meta` included; the envelope (`jsonrpc`, `id`) and HTTP or SSE framing
    excluded. The boundary fixture is sized from a wire capture. A result
    of exactly `maxResponseBytes` passes. One byte more returns
    `response_too_large`, and nothing partial is sent.
  - A page holds at most `maxItemsPerPage` items.
  - The cursor is opaque and bounded. A tampered cursor returns
    `invalid_input`.
- [ ] S1a-T7. `maxConcurrentCalls` calls are held at a barrier inside the
  resolver, so all of them are in flight. One more call is then refused with
  `quota_exceeded`. After release, the held calls succeed. A call past
  `callTimeout` returns `timeout`.
- [ ] S1a-T8. Sinks:
  - A panicking resolver yields only `internal`, with the tool id and
    correlation id. A sentinel inside the panic value is absent from the
    response, logs, spans and metrics.
  - A sentinel in a malformed request rejected by the SDK's or the HTTP
    server's parser is absent from every log, span and metric.
  - A sentinel in a declared, schema-valid result field appears in the
    success response only, in `structuredContent` and any mirrored text
    content, and in no sink.
  - A sentinel in a snapshot field outside the tool's `fields` projection, on
    an item that is otherwise returned, is absent from the complete response
    bytes (every `content` item, `structuredContent`, `_meta` and the
    envelope) and from every sink.
- [ ] S1a-T9. A fixture whose result breaks `outputSchema` returns
  `schema_violation`.
- [ ] S1a-T10. No outbound activity and no model:
  - zero outbound connections and zero DNS lookups, by the process-level
    observation above, with its positive control recorded;
  - the binary links no model client, checked at build level.

### MP2a

- [ ] MP2a-T1. Route binding:
  - The runtime takes the endpoint only from the route binding.
  - A client-supplied copy of the binding header is stripped or overwritten at
    ingress. This is tested against the ingress configuration or an
    equivalent fixture.
  - A request that reaches a pod without the route is refused.
  - From a pod in another namespace, a direct connection to a runtime pod
    carrying a forged binding header is refused, while the same request
    through the ingress route succeeds.
- [ ] MP2a-T2. Aliases. An unmapped alias returns 404. A mapped alias resolves
  to the canonical endpoint and revision.
- [ ] MP2a-T3. Publishing:
  - Two concurrent publishes with the same expected version: exactly one
    succeeds, and the other gets a conflict.
  - The active pointer never references a missing revision.
  - Database permissions refuse an update or delete of a revision row.
- [ ] MP2a-T4. Lost notification. With `NOTIFY` suppressed, the new revision
  is served within the reconcile interval `R`, and never later than the
  staleness bound `S`.
- [ ] MP2a-T5. Reconnect:
  - A dropped database connection triggers a full reconcile on reconnect.
  - While disconnected for longer than `S`, the affected endpoints fail closed
    with a typed error.
  - `LISTEN` works on the actual pooler mode, or the stage fails.
- [ ] MP2a-T6. A deleted or revoked endpoint is refused within the bound, and
  its cache entries are purged.
- [ ] MP2a-T7. Tenant cache isolation. Two synthetic tenants have identical
  endpoint names, tool ids and arguments. The counting resolver shows no
  cross-tenant hit.
- [ ] MP2a-T8. Quota fairness. Tenant A saturating its quota causes no refusal
  for tenant B within B's quota. Per-tenant concurrency bounds hold.
- [ ] MP2a-T9. Audit isolation:
  - A query by tenant A never returns tenant B's rows.
  - Rows hold only allowlisted metadata.
  - Argument, result and secret sentinels are absent.
- [ ] MP2a-T10. Typed outcomes. Each outcome class in design.md is produced by
  a fixture and recorded with the right class. Error responses, logs, spans,
  metrics and audit carry nothing outside the metadata allowlist.
- [ ] MP2a-T11. Network bypass proof, from an ephemeral probe pod with the
  runtime's pod labels and ServiceAccount:
  - Positive controls: without the policy, the probe reaches a synthetic
    target of each class: a pod IP, a Service IP, a node address, a
    metadata-address stand-in, an IPv6 target, Vault directly, and a public
    address that is not allowlisted. A class without a reachable control
    fails the test. The one exception is the design.md rule for a cluster
    with no IPv6 route at all, recorded from the node's routing table.
  - With the policy, every one of those dials fails at the network layer.
    Only the proxy and the named dependencies are reachable.
  - Mutation: with the NetworkPolicy removed in a test namespace, the same
    test must fail.
  - Flag gate, through the test-only network-target adapter, each as its own
    case:
    - positive control: with the flag `true`, a revision with a synthetic
      target loads, and its call reaches the proxy and the allowlisted
      fixture;
    - with the flag `false`, loading that revision is refused;
    - a revision loaded while the flag was `true` is refused at call time
      once the flag is `false`, and no request reaches the proxy.
- [ ] MP2a-T12. Proxy policy:
  - Positive control: an allowlisted host with stable public DNS succeeds
    through the proxy.
  - A host that is not allowlisted is refused.
  - Tenant attribution: with a host approved only for tenant B, B succeeds,
    A is refused, and a request with missing or mismatched attribution is
    refused.
  - Target attribution within one tenant: a request asserting target X for a
    host that belongs to target Y, both approved for tenant A, is refused.
  - Every address class of design.md ("Controlled egress", step 4) is
    refused after resolution, each as its own case.
  - An allowlisted name that resolves to a private, CGNAT, IPv4-mapped or
    NAT64 address is refused after resolution.
  - A DNS answer mixing public and private addresses is refused.
  - DNS rebinding: an allowlisted name that answers a public address at the
    proxy's check and a refused address at connect time. The proxy connects
    to the checked address or fails, and the rebound address receives
    nothing. This gates MP2a; MP2b-T4 repeats it through the adapter.
- [ ] MP2a-T13. Ordered flag and policy sequence:
  - The check enumerates every replica that can still serve or finish a
    call: ready pods and terminating pods, from the pod list rather than the
    ready endpoints or the metric alone. A replica that does not answer
    counts as enabled.
  - While any replica still reports the flag enabled, or a network call is
    still in flight, the disable procedure refuses to continue to the policy
    change.
  - A replica that starts terminating with a network call in flight blocks
    the policy change until the call ends or the pod is gone.
  - While the bypass proof is not green on the live namespace, enabling the
    flag is refused.
  - A deliberate mutation is caught. Removing the policy before the flag
    reaches every replica makes the check fail.

### MP2b

- [ ] MP2b-T1. A forbidden operation is refused at lowering, with a named
  reason. Forbidden means not allowlisted, or not GET. Separately, a
  definition edited after lowering is refused at load on the compiler-input
  digest.
- [ ] MP2b-T2. Path and query mapping produces exactly the expected URL, with
  correct escaping and headers. There is exactly one upstream request per
  call, and no caller-controlled host, header or path.
- [ ] MP2b-T3. An upstream resolving to any refused address class gets zero
  requests: the fixture records none. A redirect produces exactly one request,
  the initial one. The call fails with a typed error, and the `Location` is
  never requested.
- [ ] MP2b-T4. DNS rebinding between the proxy's check and its connect. The
  proxy connects to the checked address or fails, and the rebound address
  receives nothing. This is tested at the proxy, because the application
  cannot see the connected address through it.
- [ ] MP2b-T5. Caps:
  - The timeout fires at `callTimeout`, within the stated tolerance.
  - A body at the cap passes. One byte more is refused.
- [ ] MP2b-T6. Drift:
  - A response failing `outputSchema` returns `schema_violation`.
  - A new spec digest requires re-lowering.
  - Drift that still matches the schema is documented as undetected.
- [ ] MP2b-T7. No credentials before MP3a:
  - MP2b targets use `outboundAuth: none`.
  - A revision with a credential reference is refused at load until MP3a's
    isolation mechanism is accepted.
  - The inbound `Authorization` header is never forwarded.
  - Header and token sentinels are absent from every sink.
- [ ] MP2b-T8. Lowering refuses every unsupported construct listed in
  design.md, each with its named reason.
- [ ] MP2b-T9. HTTP actions use the same dispatcher and egress path. The
  binary contains no second HTTP client for targets, checked at build level.

### MP2c

- [ ] MP2c-T1. Projection, rename and filter outputs equal the expected
  fixtures. Missing stays missing, null stays null, and an upstream error
  stays an error.
- [ ] MP2c-T2. An over-bound response returns `truncated: true` and a
  `nextCursor`, both declared in the compiled `outputSchema`. Following the
  cursor yields every remaining item once, with no duplicates or gaps. A
  cursor replayed against another revision or query returns `invalid_input`.
- [ ] MP2c-T3. `structuredContent` validates against `outputSchema`. A failure
  returns `schema_violation`.

### MP3a

- [ ] MP3a-T1. A token is accepted when all of these hold:
  - `iss` is the MCTL authorization server's issuer;
  - `aud` is the canonical resource;
  - the authoritative source agreed in MP3a returns scope `mctl` and an active
    state for the grant that issued this token, consistent with its
    principal, client and audience.
- [ ] MP3a-T2. Each of these is refused:
  - wrong `aud`;
  - the `aud` of another tenant's endpoint;
  - a token for another endpoint of the same tenant;
  - the `aud` of an unmapped alias;
  - wrong `iss`, including the ZITADEL issuer;
  - expired, or `nbf` in the future when present (the token at the pin has
    no `nbf`; MP3a decides with mctl-api whether it is minted);
  - `alg` not pinned, or `none`;
  - missing scope;
  - an unknown `kid` after one refetch;
  - a grant revoked while the access token is still unexpired, within the
    stated bound;
  - a grant revoked and then re-granted for the same principal, client and
    audience, presented with the original, still unexpired token;
  - the grant source unavailable, timing out or answering malformed (fail
    closed);
  - a missing or mismatched principal, tenant or client.
- [ ] MP3a-T3. Scope and per-tool policy are checked at call time, not only at
  `tools/list`.
- [ ] MP3a-T4. JWKS:
  - After rotation, a removed `kid` is refused once the cache bound passes.
  - During an outage, cached keys are used until their bound, then the call
    fails closed.
  - Keys are fetched only from the in-cluster Service URL, never from the
    public hostname.
- [ ] MP3a-T5. RFC 9728:
  - The metadata document is exact per endpoint: the resource is the canonical
    one, and `authorization_servers` names the MCTL authorization server.
  - A 401 carries a `WWW-Authenticate` header that points to it.
- [ ] MP3a-T6. CIMD and PKCE with an exact redirect, against a fixture
  authorization server. DCR behaves as decided in MP3a.
- [ ] MP3a-T7. A direct-host client works without the Cloudflare Portal.
- [ ] MP3a-T8. Outbound Vault references:
  - They are scoped to tenant, endpoint and target.
  - A rotation is picked up within its bound.
  - A revoked credential makes calls fail closed.
- [ ] MP3a-T9. Credential isolation in the shared runtime:
  - The shared runtime's ServiceAccount cannot read any tenant credential path
    in Vault.
  - With per-tenant workers: tenant A's worker cannot read tenant B's path.
  - With a broker: a request asserting tenant A cannot obtain tenant B's
    credential, and an unauthenticated assertion is refused. The broker
    originates the upstream HTTPS request; a `CONNECT` request through it is
    refused.
  - A worker or broker request for a target that its endpoint's current
    revision does not name, within the same tenant, is refused.
  - Credential sentinels are absent from every sink.
  - An upstream fixture that echoes its injected credential into a declared
    field does not get that value to the client.

### MP3b, MP4, MP5

Outlines only. The detailed oracles are written in those slices' own
proposals:

- **MP3b:** consent; token custody; refresh and revocation while a call is
  active; user/tenant/resource binding; no shared grants.
- **MP4:** domain takeover and deletion; publish and rollback through the
  control API; console authorization; usage attribution.
- **MP5:**
  - revocation while active;
  - stale configuration;
  - cache namespaces at scale;
  - fault recovery;
  - noisy-neighbour limits;
  - measured benchmarks.

## Rollback

This proposal changes only the proposal files. Rolling it back means reverting
this directory in mctl-gitops; no service, repository or configuration was
changed.

For future slices:

- **S1b.** A release is rolled back by a git revert of the release and its
  ConfigMap, which Argo CD syncs. Removing the release removes its extra
  ingress path. The mctl-web release serving `/` is never modified.
- **MP2a onward, tenant configuration.** Rollback moves the active pointer back
  to an earlier immutable revision by CAS, with an audit row. Nothing is
  rebuilt or redeployed.
- **MP2a onward, runtime, namespace and network policy.** They roll back by a
  gitops revert.
  - Tenant targets live in the revision store, so a policy revert alone cannot
    disable them.
  - Rollback follows the ordered disable sequence of design.md ("Controlled
    egress", step 5):
    1. Set `networkTargetsEnabled: false`.
    2. Confirm every replica reports it disabled.
    3. Wait until in-flight calls drain.
    4. Only then remove or relax the policy, in a separate change.
  - Network targets are never left enabled without the policy.
