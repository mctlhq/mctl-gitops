# Spike: Declarative MCP Runtime and OpenAPI target architecture (research only)

## Context

mctlhq/.github#450 (parent #393, Agent-Native Architecture, P1) asks whether MCTL
can expose declarative, independently scoped MCP endpoints over approved data
and read-only APIs by reusing existing code and the existing GitOps deployment
path, instead of building a new gateway or hosting platform. The first two
candidate endpoints are a personal portfolio catalog (`dmitriimashkov.com/mcp`)
and the MCTL product catalog (`mctl.ai/mcp`). A later slice would add a bounded
OpenAPI read-only target adapter comparable to an AWS AgentCore Gateway OpenAPI
target, not a general MCP aggregation gateway (that remains #236 / decision D6
in `docs/plans/mcp-gateway.md`). No LLM is involved at runtime.

This proposal is the canonical spike output of one Investigator run. It is
research and design only: it records an evidence matrix, compares options,
defines a minimal versioned `MCPServerDefinition` contract, a future acceptance
plan, a hosting assessment and a decision. It stops at `proposed` for
independent review; implementation of any slice needs a separate owner GO.
Every claim that was not exercised is marked `NOT_RUN`; every source that
could not be read is marked `not observed`.

## User stories

- AS the platform owner I WANT a sourced build-vs-reuse decision for declarative
  MCP endpoints SO THAT I can approve or refuse a minimal next slice without
  starting a new gateway, repository or service by default.
- AS a reviewer I WANT every reuse claim pinned to repo, path and SHA, and every
  unverified claim tagged `NOT_RUN` SO THAT I can check the evidence
  independently.
- AS an MCP client user I WANT to discover a public, read-only catalog at a
  stable URL without OAuth SO THAT I can query approved public content.
- AS a security reviewer I WANT inbound identity, outbound credentials, SSRF
  defence and schema-drift behaviour specified before any code exists SO THAT a
  later implementation cannot weaken existing controls.
- AS the #236 owner I WANT this work to stay independent of the Cloudflare MCP
  Portal and of the deferred aggregation gateway SO THAT D6 is unchanged.

## Acceptance criteria (EARS)

Spike deliverables (this proposal):

- WHEN the proposal is reviewed THE SYSTEM SHALL provide an evidence matrix
  covering transport/registration/filtering, schema validation, CIMD and
  protected-resource metadata, outbound egress client, error redaction,
  auditing/tracing, GitOps provisioning and policy, each with repo, path, SHA,
  coupling, reuse mode (extract / wrap / existing dependency / not reusable)
  and migration cost.
- WHEN the proposal is reviewed THE SYSTEM SHALL compare options A (site
  handlers + shared content contract), B (shared SDK + one configurable binary,
  one deployment per endpoint), C (pooled multi-tenant runtime) and D (#236
  aggregation), and compile-time OpenAPI generation vs runtime interpretation vs
  reusable upstream adapter, and SHALL state one decision from
  `REUSE_SITE_HANDLERS | SHARED_SDK | BOUNDED_TARGET_RUNTIME | DEFER`.
- WHEN the proposal is reviewed THE SYSTEM SHALL contain a sample versioned
  `MCPServerDefinition` with endpoint identity, owner, content/spec digest,
  explicit tool ids and schemas, target refs, effect class, resource/authority,
  limits and provenance.
- WHEN the proposal is reviewed THE SYSTEM SHALL contain a future acceptance
  plan with test oracle, fixtures and stop conditions, explicitly not executed.
- WHEN the proposal is reviewed THE SYSTEM SHALL contain an S4 hosting and
  effort/cost/risk matrix for S1-S4 (managed and self-service) and the optional
  pooled model, with stated workload assumptions.

Invariants for any later implementation (design constraints recorded here):

- WHILE an endpoint is anonymous and public THE SYSTEM SHALL serve only content
  from an explicitly approved snapshot whose digest is pinned in the definition,
  with no write tools, no admin surface, no lead writes and no private GitHub
  data.
- WHILE an endpoint serves a definition THE SYSTEM SHALL expose exactly the tool
  ids listed in that definition and SHALL refuse `tools/call` for any other name.
- IF a definition references an upstream target THEN THE SYSTEM SHALL call only
  the fixed base URL and pinned spec digest in the definition, only the
  allowlisted `operationId`s, and SHALL refuse any caller-supplied URL, host,
  header or path segment outside the declared parameters.
- IF an upstream response exceeds the declared size or time limit, redirects,
  or resolves to a loopback, link-local, private or cluster address THEN THE
  SYSTEM SHALL fail the call with a redacted error and make no further request.
- IF the upstream spec digest observed at load differs from the pinned digest
  THEN THE SYSTEM SHALL refuse to start (or keep the last good revision) rather
  than serve drifted tools.
- WHILE an endpoint is protected THE SYSTEM SHALL validate issuer, audience
  equal to its own resource identifier, and scopes on every request, and SHALL
  never forward the inbound token to an upstream (no token passthrough).
- WHILE handling any request THE SYSTEM SHALL make zero model calls.
- IF a request arrives for an unknown host or a resource belonging to another
  endpoint THEN THE SYSTEM SHALL refuse it without revealing the other
  endpoint's tools or content.

## Out of scope

- Any implementation, code execution, benchmark, external MCP or OAuth call,
  live target, production change, new repository, new service, new CRD,
  credential, or public endpoint in this run.
- Changes to the Cloudflare MCP Portal (#35/#44), the deferred aggregation
  gateway (#236, D6), #412 identity/EMA, #430 App Builder, #416 Workspace,
  #436 local connectors, #405 Tasks, #409, #411, #376/#396, #349, #425,
  #427/#428 commercialization and first-revenue scope.
- Pricing or billing implementation; creating follow-up issues; the
  `agents:intake` label.
- A new auth, policy, registry, agent-definition or telemetry plane.

## Open questions

- External benchmark documents (AWS AgentCore Gateway OpenAPI target/outbound
  auth, MCP CIMD posts, FastMCP OpenAPI, IBM Context Forge, Azure APIM MCP) were
  not fetched in this run: their schema subsets, licences and releases are
  `NOT_RUN` and must be pinned before any dependency choice.
- Whether `mctl.ai/mcp` is the right public path: mctl-web routing at
  `e5d77fc` must be confirmed to have no `/mcp` page or onboarding link that
  would collide; `api.mctl.ai/mcp` is the existing authenticated platform
  endpoint and must not be confused with a public catalog.
- Which tenant hosts S1: `labs` is at its Service quota (25/25 used, observed
  2026-12-01), so a new Service there needs a quota change or placement in
  another tenant (`admins` has 9/10).
- Content owner sign-off for "approved public snapshot" of portfolio content and
  of the MCTL product catalog (#349 owns the public catalog content).
- Which existing repository hosts the shared `mcpdecl` module and
  `cmd/mcp-catalog`. This proposal prefers mctl-telegram, which holds the
  newest netsafe/egress/catalog code and mcp-go v1.4.0, as public `pkg/`. The
  alternative is mctl-api `pkg/` (mcp-go v1.0.0). No new repository is
  recommended until a second consumer exists.
- `https://mctl.ai/mcp` is linked from the archived mctl-mcp README as the
  platform MCP onboarding URL. Serving a public catalog there changes what that
  link returns, so the owner should decide between `mctl.ai/mcp` and another
  path, and whether to update the legacy link.
- Whether the `/mcp` extra ingress may reuse the site's existing TLS secret
  without a second cert-manager order (`NOT_RUN`).

## Amendment for independent review (2026-12-02)

This section supersedes conflicting earlier recommendations, not the original evidence or NOT_RUN labels. Owner's MP0 addendum on #450 and planning epic #451 are authoritative for candidate architecture constraints. The decision SHARED_SDK is provisional until independent review; a platform roadmap already exists, with no implementation authorization.

- S1a: two disjoint synthetic public-catalog fixtures, one or two explicit read-only tools each; local only, fixed reviewed JSON data, no OAuth, OpenAPI, outbound/model calls, deployment, new repository or live content. Test real MCP initialize/list/call, schema/digest mismatch, unknown host and cross-catalog/cache denial, bounded request/response/concurrency and zero outbound connections.
- MP2a must prove tenant-bound routing and isolation, immutable content-addressed revision snapshots, atomic CAS active-pointer publish, authoritative reconciliation after reconnect/startup/periodic checks (LISTEN/NOTIFY only an invalidation hint), tenant quotas and controlled default-deny network egress BEFORE MP2b HTTP targets. MP2c handles bounded deterministic projection. No extra broker by default.
- For protected resources, require canonical verified endpoint identity (not caller-controlled Host), exact issuer/audience/resource, principal/tenant/client/current scope and grant/revocation checks, no token passthrough. Test aliases, key changes and stale grants.
- Before selecting SDK, repository or adapter, independently verify pinned evidence, current versions/licences, external comparators, and simpler alternatives; report gaps honestly. Update effort/risk by MP2a/b/c, MP3a/b and MP5. Forgejo placement remains contingent on #1169, not a blocker to S1a. Existing D6 and first-revenue gates unchanged.
- S1b remains separately approved: portfolio preview first; resolve path/legacy link, quota, TLS, public disclosure and content approval before publication. No grant decision or change of status follows from this amendment.
