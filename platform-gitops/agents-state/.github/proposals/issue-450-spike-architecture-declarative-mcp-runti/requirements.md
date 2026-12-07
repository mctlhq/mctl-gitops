# Spike: Declarative MCP Runtime and OpenAPI target architecture (research only)

## Context

mctlhq/.github#450 (parent #393, Agent-Native Architecture, P1) asks whether
MCTL can expose declarative, independently scoped MCP endpoints over approved
data and read-only APIs by reusing existing code and the existing GitOps path,
instead of building a new gateway or hosting platform from scratch. The first
two candidate endpoints were a personal portfolio catalog
(`dmitriimashkov.com/mcp`) and the MCTL product catalog. By owner decision
(task 3, 2026-12-07), the portfolio endpoint is served by mctlhq/portfolio#231,
a Cloudflare Worker, outside this proposal. The product catalog gets its own
path on the `mctl.ai` host, which is not `mctl.ai/mcp`. Later stages add
bounded target adapters (an OpenAPI subset and explicit HTTP actions),
comparable to an AWS AgentCore Gateway OpenAPI target. They do not add a
general MCP aggregation gateway, which stays with #236 (decision D6 in
`docs/plans/mcp-gateway.md`). No LLM is involved at runtime.

Two owner inputs bind this proposal. They supersede its original
per-endpoint-only conclusion:

- the MP0 SaaS architecture addendum on #450 (2026-12-01);
- the planning epic mctlhq/.github#451 (stages MP0-MP6). Its destination is
  external self-service MCP hosting on a multi-tenant, shared, stateless
  runtime.

#451 is planning only. Neither #451 nor this proposal authorizes
implementation, a new repository, a new service or a deployment.

History of this proposal:

- 2026-12-01: written by one Investigator run.
- 2026-12-02: amended through mctl-gitops#3149 after an advisory review.
- 2026-12-07: this revision, after the independent Codex and Antigravity
  review of 2026-12-06
  (https://github.com/mctlhq/.github/issues/450#issuecomment-7466650228). It
  folds the earlier amendment and the review findings into the main text,
  instead of appending deltas that contradict it.
- 2026-12-07, second amendment: answers the task 1 review of that revision
  (https://github.com/mctlhq/.github/issues/450#issuecomment-7467637932,
  CHANGES_REQUESTED).
- 2026-12-07, third amendment: folds in the owner's task 3 decisions
  (https://github.com/mctlhq/.github/issues/450#issuecomment-7468280168). Task 1 is repeated once, on
  this revision's digest.
- 2026-12-07, fourth amendment: answers that repeat review
  (https://github.com/mctlhq/.github/issues/450#issuecomment-7473976424,
  CHANGES_REQUESTED, narrow). By owner decision, task 1 closes with a narrow
  re-check of these findings only.
- 2026-12-07, fifth amendment: fixes the three regressions that re-check
  found (https://github.com/mctlhq/.github/issues/450#issuecomment-7474937060). Task 1 is closed as `PASS_WITH_NOTES` by owner decision.

It is research and design only, and it stops at `proposed`. Every claim that
was not exercised is marked `NOT_RUN`. Every source that could not be read is
marked `not observed`. This revision ran no code, no benchmark and no live
probe.

## User stories

- AS the platform owner I WANT a sourced build-vs-reuse decision for
  declarative MCP endpoints SO THAT I can approve or refuse a minimal next slice
  without starting a new gateway, repository or service by default.
- AS the platform owner I WANT the stages ordered so that no network target
  adapter exists before the shared tenant core and an enforced egress boundary
  SO THAT the first HTTP adapter is neither throwaway work nor an SSRF path.
- AS a reviewer I WANT every reuse claim pinned to repo, path, line and SHA,
  every change since the pin recorded, and every unverified claim tagged
  `NOT_RUN` SO THAT I can check the evidence independently.
- AS an MCP client user I WANT to discover a public, read-only catalog at a
  stable URL without OAuth SO THAT I can query approved public content.
- AS a future tenant (MP4) I WANT my endpoint, revisions, caches, quotas,
  credentials and audit isolated from every other tenant SO THAT another
  tenant's traffic, bug or token cannot reach my data.
- AS a security reviewer I WANT endpoint identity, inbound authorization,
  outbound credentials, egress and redaction specified before any code exists
  SO THAT a later implementation cannot weaken existing controls.
- AS the #236 owner I WANT this work to stay independent of the Cloudflare MCP
  Portal and of the deferred aggregation gateway SO THAT D6 is unchanged.

## Acceptance criteria (EARS)

Spike deliverables (this proposal):

- WHEN the proposal is reviewed THE SYSTEM SHALL provide an evidence matrix
  that covers:
  - transport, registration and filtering;
  - schema validation;
  - CIMD and protected-resource metadata;
  - the outbound egress client and the network enforcement point;
  - error redaction;
  - auditing and tracing;
  - GitOps provisioning and policy.

  Each row SHALL give repo, path, line range and SHA, plus test evidence where
  it exists. Each row SHALL state its review status, its reuse mode
  (extract / wrap / existing dependency / pattern only / not reusable), any
  coupling as part of its caveat, and the change since the pin in the cited
  paths.
- WHEN the proposal is reviewed THE SYSTEM SHALL compare:
  - options A (site handlers with a shared content contract), B (shared SDK
    with one configurable binary per endpoint), C (pooled multi-tenant runtime)
    and D (#236 aggregation);
  - compile-time OpenAPI generation, runtime interpretation and a reusable
    upstream adapter.

  It SHALL state one decision from
  `REUSE_SITE_HANDLERS | SHARED_SDK | BOUNDED_TARGET_RUNTIME | DEFER` and say
  what evidence would change it.
- WHEN the proposal is reviewed THE SYSTEM SHALL contain a sample versioned
  `MCPServerDefinition`. It SHALL carry:
  - the canonical endpoint identity and explicit aliases;
  - the owning tenant;
  - the content or spec digest;
  - explicit tool ids, each with an input schema and an output schema;
  - typed selectors, with no general expression language;
  - target references, the effect class and authorization;
  - inbound request, concurrency and response limits, with one oversize rule;
  - provenance, linked to the compiler output.
- WHEN the proposal is reviewed THE SYSTEM SHALL contain a future acceptance
  plan per stage, with test oracle, fixtures and stop conditions. None of it
  is executed.
- WHEN the proposal is reviewed THE SYSTEM SHALL contain separate effort
  estimates for S1a, S1b, MP2a, MP2b, MP2c, MP3a, MP3b, MP4 and MP5. Each SHALL
  state its assumptions, staffing, dependencies and cost model. No figure
  SHALL be presented as measured.

Stage order (owner MP0 addendum and #451; binding for every later slice):

- THE SYSTEM SHALL NOT enable any network target adapter (OpenAPI or HTTP
  action) until MP2a is accepted, and MP2a includes the controlled-egress gate.
- THE SYSTEM SHALL build MP2c only after MP2b, and MP3b only after MP3a is
  proven.
- S1a SHALL be local fixtures only. The S1b steps (product-catalog preview,
  then publication) SHALL each need their own owner GO.

Invariants for any later implementation (design constraints recorded here):

- WHILE an endpoint is anonymous and public THE SYSTEM SHALL serve only content
  from an explicitly approved snapshot whose digest is pinned in the definition.
  It SHALL have no write tools, no admin surface, no lead writes and no private
  GitHub data.
- WHILE serving a request THE SYSTEM SHALL take the endpoint from a trusted
  route binding to one canonical tenant, endpoint and revision: an ingress
  route or a configured listener. A caller-supplied `Host` or header SHALL
  never select it. An alias SHALL be served only if it is explicitly mapped to
  the same canonical resource. From MP2a, the shared runtime's MCP port SHALL
  accept connections only from the ingress controller, or SHALL verify an
  authenticated route assertion. A binding header on any other connection
  SHALL NOT select an endpoint.
- WHILE an endpoint serves a revision THE SYSTEM SHALL expose exactly the tool
  ids listed in that revision and SHALL refuse `tools/call` for any other name.
- IF a request arrives for an unknown endpoint, or for a tool or resource of
  another endpoint, THEN THE SYSTEM SHALL refuse it without revealing the other
  endpoint's tools or content.
- WHEN a call arrives THE SYSTEM SHALL bind the endpoint from the route
  without reading the body. It SHALL then check the endpoint's request-size
  bound before parsing, and validate the arguments against the declared input
  schema, all before any resolver or upstream call. Binding SHALL use only
  the request line and headers, and an unbound route SHALL be answered before
  any body is read. Every body that is read SHALL also be bounded by a fixed
  global cap. The system SHALL bound concurrency per endpoint and per tenant.
  Tracing and typed-error recovery SHALL wrap the whole pipeline.
- IF a result fails its declared output schema, or exceeds `maxResponseBytes`,
  THEN THE SYSTEM SHALL refuse it with a typed error. Truncation with an
  explicit marker is allowed only from MP2c.
- IF a definition references an upstream target THEN THE SYSTEM SHALL call
  only the fixed base URL and the pinned spec digest in the definition, and
  only the allowlisted `operationId`s. It SHALL refuse any caller-supplied URL,
  host, header or path segment outside the declared parameters.
- WHILE any network target exists THE SYSTEM SHALL send outbound traffic only
  through two layers. The first is a default-deny network boundary, enforced
  independently of the application. It covers the shared runtime and the MP3a
  workers or broker. The second is a guarded egress proxy, which SHALL:
  - enforce each tenant's own target allowlist, attributing every request to
    its tenant and target by a mechanism the proxy verifies, and refuse a
    request with missing or mismatched attribution;
  - check the resolved address and the address it actually connects to, for
    IPv4, IPv6 and IPv4-mapped forms;
  - pin the connection to the checked address, so DNS rebinding cannot
    switch it;
  - refuse loopback, private, link-local, CGNAT, cluster, node and metadata
    addresses.

  The application keeps defence-in-depth checks it can actually make: the
  target against the revision, URL shape, no redirects, and bounds. Through a
  forward proxy it cannot see the connected address. Application checks alone
  SHALL NOT satisfy this invariant.
- WHILE tenant targets exist THE SYSTEM SHALL gate every network target with a
  runtime flag managed in gitops, because tenant targets live outside git. The
  flag SHALL be enabled only after the boundary is verified in place. It SHALL
  be disabled, with every serving replica confirmed disabled and drained,
  before the boundary is removed or relaxed. This is an ordered sequence of
  changes, not one commit.
- IF a definition's revision, content, spec or compiler-input digest differs
  from its expected value (design.md, "Digest contract") THEN THE SYSTEM SHALL
  refuse to load it, and SHALL keep the last good revision. An upstream
  response that fails the declared schema SHALL fail closed. Drift that still
  matches the schema cannot be detected offline; this is a stated limitation,
  not a guarantee.
- WHILE an endpoint is protected THE SYSTEM SHALL validate, on every call:
  - the exact issuer of the MCTL MCP authorization server;
  - an audience equal to the endpoint's canonical resource;
  - the scope;
  - principal, tenant and client;
  - the current grant and revocation status of the grant that issued the
    token, so a revoke followed by a re-grant does not revive an older token.

  Scope, grant and revocation status SHALL come from an authoritative source
  that fails closed, because the access token at the pin carries none of them.
  A short token lifetime alone SHALL NOT count as a current-grant check.

  It SHALL never accept a wildcard audience. It SHALL never forward the
  inbound token to an upstream.
- WHILE an endpoint calls an upstream with credentials THE SYSTEM SHALL use
  only Vault service-credential references bound to the tenant, endpoint and
  target, with narrow read access. The shared runtime's own identity SHALL
  NOT be able to read any tenant credential. Isolation comes from per-tenant
  credentialed workers or from a credential-injecting broker (design.md,
  "Identity and credentials"). Until one is accepted, the shared runtime SHALL
  serve only targets without outbound credentials. Per-user delegated OAuth
  SHALL exist only from MP3b.
- WHILE handling any request THE SYSTEM SHALL return typed errors only.
  - A successful tool response SHALL carry only the authorized result that
    validates against the tool's output schema.
  - Error responses, logs, traces, metrics and audit SHALL carry only
    allowlisted metadata, and never arguments or result data.
  - Panic recovery SHALL record a fixed outcome class and never the panic
    value.
  - No secret, token, header, credential-bearing URL or undeclared upstream
    field SHALL reach any sink.
- WHILE calling an in-cluster dependency THE SYSTEM SHALL use its in-cluster
  Service URL from a dedicated `<DEP>_INTERNAL_URL` value, never the public
  hostname. Such dependencies include the authorization server's JWKS or
  grant check, the revision store, the egress proxy, and (for the MP3a
  workers or broker only, never the shared runtime) Vault. Public
  identifiers stay public and need an allowlist entry (mctl-gitops#3284): the
  issuer string and the RFC 9728 metadata URLs. No publicly reachable
  entrypoint SHALL be added for an internal path.
- WHILE handling any request THE SYSTEM SHALL make zero model calls.
- From MP2a, WHILE serving tenant revisions THE SYSTEM SHALL keep published
  revisions immutable and content-addressed, and change the active pointer
  only by compare-and-swap. A notification SHALL be treated only as a hint,
  with authoritative reconciliation at startup, after reconnect and
  periodically. THE SYSTEM SHALL fail closed for an endpoint that is unknown,
  deleted, revoked, or stale beyond the declared bound.
- From MP2a, WHILE recording calls THE SYSTEM SHALL write tenant-scoped,
  redacted audit metadata that only the owning tenant can read.

## Out of scope

- Any implementation, code execution, benchmark, external MCP or OAuth call,
  live target, production change, new repository, new service, new CRD,
  credential or public endpoint in this proposal.
- Changes to the following: the Cloudflare MCP Portal (#35/#44), the deferred
  aggregation gateway (#236, D6), #412 identity/EMA, #430 App Builder, #416
  Workspace, #436 local connectors, #405 Tasks, #409, #411, #376/#396, #349,
  #425, #427/#428 commercialization and the first-revenue scope.
- Pricing or billing implementation; creating follow-up issues; the
  `agents:intake` label.
- A new auth, policy, registry, agent-definition or telemetry plane.
- Changes to mctl-api or mctl-telegram code, including their panic logging.
  This proposal records that state as evidence only.
- Using this proposal's DevLoop grant as an architecture decision. The
  proposal has no implementer work (tasks.md, preamble).

## Owner decisions (task 3, 2026-12-07)

Recorded on #450 (https://github.com/mctlhq/.github/issues/450#issuecomment-7468280168):

- The portfolio endpoint `dmitriimashkov.com/mcp` is mctlhq/portfolio#231, a
  Cloudflare Worker. S1b drops the portfolio steps. A later move of that
  endpoint to the MP2a runtime would be a re-publish that needs its own
  decision.
- S1a lives in mctlhq/mctl-telegram as a nested Go module with its own
  `go.mod`. The service's production module and its pinned mcp-go v1.4.0 stay
  untouched. S1a's own implementation proposal is opened there.
- The product catalog gets a separate path on the `mctl.ai` host, not
  `mctl.ai/mcp`. The legacy link in the archived mctl-mcp README changes to
  `https://api.mctl.ai/mcp` when S1b is reached: unarchive the repository,
  open a one-line PR, archive it again.
- S1b runs in tenant `admins`, where the `mctl.ai` host, its TLS and mctl-web
  live. Live Service quota is checked before S1b; a quota change is its own
  PR.
- The product-catalog content comes from #349. The owner signs off the exact
  snapshot by digest at the S1b GO, before the preview.
- This proposal's DevLoop stays open until S1a has its own proposal. No grant
  is approved for it. "Open" means the proposal is not closed or archived and
  `.status.yaml` stays `needs-triage` with its older approval; the DevLoop
  workflow run itself has finished.

## Open questions

- External comparison. The 2026-12-06 reviewers pinned it from public
  documentation and release metadata (design.md, "External comparison"). This
  revision re-checked the four open-source release tags and licences on
  2026-12-07. It is documentation only: no product was run (`NOT_RUN`), and
  schema-subset parity is unobservable.
- The exact path of the product catalog on the `mctl.ai` host, chosen in S1b.
  It is not `mctl.ai/mcp` (task 3).
- The Go MCP SDK. It stays open until S1a has run identical fixtures, on one
  pinned protocol version, against mcp-go and the official Go SDK (tasks.md,
  task 5). Where the MP2a core lives is a separate task 5 decision; Forgejo
  placement is conditional on mctl-agents#1169.
- Whether the S1b extra ingress may reuse the `mctl.ai` site's existing TLS
  secret without a second cert-manager order (`NOT_RUN`).
- How MP3a checks scope and the current grant. At the pin the access-token
  JWT has no `scope` claim, `/oauth/revoke` revokes refresh tokens only, and
  there is no introspection endpoint (design.md, evidence matrix). MP3a needs
  one of two things from mctl-api: an internal grant-status check that returns
  scope and status, or a scope claim and grant reference in the token plus a
  revocation path that reaches access tokens. Either way the token needs a
  grant reference (an id or a generation), so a re-grant does not revive an
  old token, and MP3a decides whether `nbf` is minted. This is an owner and
  mctl-api decision.
- Per-tool scopes. The MCTL authorization server issues only the scope `mctl`
  (`mctl-api@6655fe2:internal/api/oauth_handlers.go:63-64`). Per-tool scopes
  would need an mctl-api change. Otherwise per-tool authorization is
  endpoint-local policy over the principal and the grant.

Raised in the review of mctl-gitops#3322, left for the task 1 review and for
MP2a/MP2c design (owner, 2026-12-07):

- Which tenant-attribution mechanism the egress proxy uses. Attribution
  itself is now a requirement (Invariants; design.md "Controlled egress",
  step 2; MP2a-T12). Choosing between a verified per-request assertion, a
  proxy instance per tenant, or an equivalent is an MP2a decision.
- One cursor format for page cursors and resumption after truncation, so that
  a tool with both pagination and MP2c truncation resumes without gaps or
  duplicates.
