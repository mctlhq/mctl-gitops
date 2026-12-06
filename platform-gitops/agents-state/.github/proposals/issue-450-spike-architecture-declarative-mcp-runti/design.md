# Design — MP0 consolidated revision (2026-12-07)

Research only. This replaces the conflicting normative sections of the initial report and #3149. Source: #450/#451, independent Codex/Antigravity reviews at https://github.com/mctlhq/.github/issues/450#issuecomment-7466650228; prior documents remain in Git history. The review reported source inspection by Codex, not by Antigravity. No implementation, benchmarks, live probes or independent receipts were produced by this revision.

## Architecture decision: SHARED_SDK — provisional / revise
The product destination is a MCTL-owned multi-tenant shared runtime, not one permanent pod per tenant. Adopt a language-neutral versioned endpoint contract first. Compare (A) site-specific static handlers, (B) one configurable private Go fixture binary using each Go SDK, (C) shared multi-tenant control/data plane (required destination, not yet proven), (D) #236 aggregation (deferred, distinct). Same synthetic fixture, compare correctness, API fit, maintenance, dependency/licence, build size, measured runtime cost and ownership. No SDK extraction until duplicate consumers and review establish a useful boundary. Choose repository after evidence; private GitHub vs Forgejo conditional on #1169 SOURCE_BINDING_FIRST and #1173/#1174. No repository creation or migration here.

## Control and data plane
```
Operator -> validate/lower explicit definition -> immutable revision store -> atomic active pointer
Verified ingress -> canonical endpoint binding -> tenant + revision -> auth/policy -> bounded dispatcher
                                              -> static resolver (MP1/MP2a)
                                              -> guarded egress (MP2b after MP2a)
                                              -> deterministic projection (MP2c)
                                              -> typed redacted result/audit
```
GitOps owns runtime infrastructure and policies, PostgreSQL candidate owns tenant configuration. Transaction: validate and hash canonical bytes (definition, snapshot, compiler version and target/spec artifact digest); insert immutable revision, CAS expected active revision, append tenant audit in one transaction. Resolve only trusted routing metadata from authenticated ingress; strip client-supplied forwarded headers, deny unknown host/path and unauthorized aliases. Cache key includes tenant, endpoint, revision and authority where relevant. LISTEN/NOTIFY hints trigger reads; use dedicated session if pooler requires it, startup/reconnect/periodic reconciliation, stale bound and fail closed on deletion/revocation/unknown. 200ms convergence is hypothesis only. Runtime may not read arbitrary filesystem or secrets in definition. No per-edit Argo sync in shared mode.

## Candidate contract (not approved schema)
```yaml
apiVersion: mcpdecl.mctl.ai/v1alpha1
kind: MCPServerDefinition
metadata: {tenant: fixture-a, endpoint: catalog-a, revision: 1}
spec:
  resource: https://catalog-a.example.invalid/mcp
  auth: {mode: anonymous}
  snapshot: {ref: fixture-a.json, digest: "sha256:<canonical-bytes>"}
  limits: {requestBytes: 8192, responseBytes: 65536, timeoutMs: 5000, maxConcurrent: 4, maxItems: 50}
  tools:
    - id: list_projects
      effect: read
      requiredScopes: []
      inputSchema: {type: object, additionalProperties: false, properties: {}}
      outputSchema: {type: object, required: [projects], additionalProperties: false, properties: {projects: {type: array, maxItems: 50, items: {type: object, required: [slug], additionalProperties: false, properties: {slug: {type: string}}}}}}
      source: {kind: static, selector: list_projects}
provenance: {sourceRef: synthetic-fixture, compilerDigest: "sha256:<artifact>"}
```
MP1 numeric values are proposed test limits, not production SLO. Reject oversize results with typed error (no silent truncation); MP2c may add an explicitly contracted pagination/truncation marker. Reject unknown fields, duplicate IDs, unknown selector, malformed/digest-mismatched definitions, non-read effects, unbound tool/operation. No general JSONPath or runtime expression. Validate input and output; emit structuredContent plus compatible text, 202 empty for accepted notifications. Pin supported protocol versions and negotiation tests. Per-tool scopes for protected stage must be mapped to actually issued scope plus server-side authority, not invented scope names.

## MP1 reference and deployment
portfolio#231 (updated 2026-12-07) defines a separate TypeScript Worker, four tools, exact /mcp and /mcp/ routes, same-release canonical catalog digest, no outbound/storage/model calls, 64 KiB cap and approximate per-location rate limit. Use its schema/provenance and host test matrix as reference once implemented; do not count it as live proof or a second Go consumer. Human bootstrap and protected CI environment remain separate. No duplicate deployment or route takeover. Product catalog is separate #349 content approval; legacy mctl.ai/mcp onboarding may conflict. Verify DNS/TLS/quota/live routes independently before preview or publication. Historical labs 25/25 Service slots is not current measurement.

## MP2a mandatory egress and isolation
Before any MP2b adapter, prove independent default-deny network boundary (actual CNI/NetworkPolicy plus guarded proxy or equivalent, selected on evidence). Block direct bypass; only narrow required dependencies reachable. Guard fixed approved destination at resolve and connected IP, IPv4/IPv6/mapped, mixed DNS, private/cluster/node/link-local/CGNAT denial; no caller URL, remote refs, redirects, arbitrary headers or proxy. Bound time, response/request size and concurrency per tenant. Test bypass from runtime independent of app checks. Reuse PA netsafe patterns only after exact source/test inspection; app checks alone do not satisfy network boundary. Tenant quotas and cache isolation tested in the same shared process; audit only allowlisted metadata.

## MP2b / MP2c
Review-time lowering from pinned local OpenAPI 3.0/3.1 subset into immutable explicit tool/operation mappings; no arbitrary runtime spec parser, remote refs or code. Initially GET, primitive path/query string/int/bool, local refs, reviewed JSON 200 response. Reject unsupported serialization, polymorphism, body/header/cookie parameters, callbacks and webhooks. HTTP Action uses the same bounded dispatcher, fixed reviewed method/path and schemas, synthetic read-only effect oracle; GET is not proof of safety. Runtime checks compiler/spec/definition linkage and validates response; cannot detect schema-compatible upstream semantic drift, so pin target contract/revision where available and require external version/effect evidence. MP2c adds typed deterministic projection, rename/filter/array limits, explicit incomplete/pagination semantics; no arbitrary expressions. Baseline bounds already mandatory.

## MP3 identity and credentials
Use existing MCTL MCP AS (advertised issuer from its BaseURL, candidate https://api.mctl.ai) separately from upstream ZITADEL OIDC issuer https://auth.mctl.ai. Verify deployed issuer and registered resource before selecting exact values. Historical AS issues scope mctl, not catalog:read. Per-tool policy maps issued scopes and explicit current grant; check principal, tenant, client, scope, revocation and exact resource/audience at list and call time; JWT alone insufficient. Unknown/stale authority fails closed. JWKS pinned algorithm and bounded cache; define rotation/outage behavior, do not silently accept stale keys. RFC 9728 metadata, RFC 8707 resource, exact redirects/PKCE, CIMD-first and documented DCR fallback. No public route for internal connectivity. MP3a narrow Vault service credential refs tied to tenant/target, rotation and revocation; no inbound token passthrough. MP3b user-delegated OAuth separated and tested for consent, token custody, refresh/revoke, user/resource binding.

## Safe errors, audit and observability
Use typed error codes, bounded allowlisted fields only (tenant/endpoint/revision/tool, correlation, outcome, duration, bounded size/count, policy and upstream status class when safe). Never log raw panic or arbitrary error/result strings, tool args, payloads, token or credential URLs. Synthetic sentinel checks across response/log/trace/audit; tenant-scoped access and retention; fail closed where authority unobservable. Existing middleware needs remediation before reuse: Codex cited mctl-api@6655fe2 internal/mcp/server.go:203,264 and mctl-telegram@e8dd948 internal/mcp/record.go:259. Redaction of text alone is insufficient.

## External comparison — reviewer-reported documentation, 2026-12-06
Source: exact independent review linked above, not newly verified in this revision. Runtime parity NOT_RUN for every row; rolling managed docs not pinned releases. Recheck versions/licenses and suitability before selection.
| Candidate | Version/license reported | Target / identity / deployment | Limits and decision |
|---|---|---|---|
| AWS AgentCore Gateway | rolling managed docs, proprietary service | OpenAPI 3.0/3.1 subset, inbound JWT/IAM, outbound OAuth/key/SigV4 | comparator; [schema](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-schema-openapi.html), [auth](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-inbound-auth.html) |
| FastMCP | v4.2.7 per Codex, Apache-2.0; Agy version differs | Python OpenAPI server, route and HTTP client credentials | explicit allowlist/header handling needed; full parity UNOBSERVABLE; [tagged docs](https://github.com/PrefectHQ/fastmcp/blob/v4.2.7/docs/integrations/openapi.mdx) |
| IBM MCP Context Forge | v1.1.2, Apache-2.0 | self-hosted gateway, inbound bearer and REST credentials | full import subset UNOBSERVABLE; [release](https://github.com/IBM/mcp-context-forge/releases/tag/v1.1.2) |
| Azure APIM | rolling managed docs, proprietary service | REST operations to tools, inbound/backend policies | 3.1 import limits; [export](https://learn.microsoft.com/en-us/azure/api-management/export-rest-mcp-server) |
| mcp-go | v1.7.0 MIT per Codex | Go transport/SDK, explicit own auth/dispatcher | same fixture comparison; [release](https://github.com/mark3labs/mcp-go/releases/tag/v1.7.0) |
| official Go SDK | v1.9.0 Apache-2.0 / retained MIT per Codex | Go transport/SDK, explicit own auth/dispatcher | same fixture comparison; [release](https://github.com/modelcontextprotocol/go-sdk/releases/tag/v1.9.0) |

## Estimates and rollout (planning assumptions, NOT_RUN)
One experienced Go/platform engineer with existing GitOps, PostgreSQL, CI and MCTL AS, plus independent reviewer/security input; engineer-days exclude owner wait, procurement, Forgejo enablement and production incidents. No committed budget or measured price. Range uncertainty high for CNI/AS/pooler.
| Slice | Engineer-days | Dependencies / evidence |
|---|---:|---|
| MP1a local fixtures and SDK comparison | 3–6 | MP0 accepted, chosen fixture host, no deployment |
| MP1b per catalog preview/publication | 2–5 each | routing/TLS/content/quota/host checks; independent portfolio track not included |
| MP2a shared core / revision / egress | 12–22 | CNI, PostgreSQL, quotas and fault/negative tests |
| MP2b guarded OpenAPI + HTTP Action | 8–15 | MP2a proven, target contract/lowering |
| MP2c projection | 3–6 | MP2b baseline bounds |
| MP3a AS + service credentials | 7–14 | verified AS/resource/grant and Vault |
| MP3b delegated downstream OAuth | 8–16 | MP3a and consent/custody |
| MP4 closed self-service | 20–40 | MP2c/MP3a, domain/usage/support; MP3b optional for service-credential pilot |
| MP5 harden/scale | 12–25 | MP4 measured load, fault tests |
Hypothesis workload: 10 requests/min/endpoint, snapshot under 1 MiB; measure 10/100/1000 synthetic endpoints only on separate GO. Cost model = allocated CPU/memory node cost + DB/storage/backup + ingress/egress + telemetry + support divided by active endpoints, also per 1k calls; compare dedicated vs pooled under same load. No sub-dollar claim. Rollback runtime via reviewed GitOps release, revisions via atomic pointer rollback with audit and revocation respected. Separate preview and production approvals; no automatic migration.

## Historical evidence inventory (2026-12-01, retained for provenance only)
The following original evidence is not normative design. All NOT_RUN/not observed tags remain; historic reuse/capacity claims are not accepted guarantees. Codex's 2026-12-06 pinned-source review confirmed stateless transport, catalog pin, audience issuance and RFC9728 handler but contradicted universal redaction, redirect-free discovery and absolute probe secrecy; see full review for source lines/test references. Agy lacked repo access. Re-pin current heads and verify delta before architecture approval; live quota, CNI, TLS, OAuth, portal and benchmarks remain unverified.
## Current state

### Evidence pins (read 2026-12-01)

| Repository | SHA read | Used for |
| --- | --- | --- |
| mctlhq/.github | `3818e531a2a733b11f5f12f3c3b39ce2d1e7a228` | `docs/plans/mcp-gateway.md`, `docs/spikes/mcp-gateway-g0.md`, `roadmap/epics/mcp-gateway.yaml`, `AGENTS.md` |
| mctlhq/mctl-api | `6655fe204903aa05ebf74a99b83889161240c3c5` (issue pin) | `internal/mcp/server.go`, `internal/auth/cimd/*`, `internal/auth/oauth_resource.go`, `internal/auth/oauth_downstream.go`, `internal/openapi/*`, `go.mod` |
| mctlhq/mctl-telegram | `e8dd948e35938ba0a44c1bc82818b6d906065e03` (issue pin) | `internal/mcp/{server.go,descriptors.go}`, `internal/oauth/{cimd/,cimd_client.go}`, `internal/netsafe/netsafe.go`, `internal/pa/{egress,catalog,connector,linking}`, `internal/mcpprobe`, `go.mod` |
| mctlhq/portfolio | `c6a44ff5e5fbfa93a6ad870eae995fadb469abf4` | `src/data/metrics.json`, `src/data/stack-evidence.json`, `nginx.conf` |
| mctlhq/mctl-web | `e5d77fc36cc209551ee5f88493614ad491e2b384` | `app/pages/` tree, `nuxt.config.ts` |
| mctlhq/mctl-mcp | `dee1edf00123cbf7a5f97d8f420066c18cb3720c` | archived JS stdio/SSE server; README link to `https://mctl.ai/mcp` |
| mctlhq/newton-mcp-gateway | `03d19c2038ce61a4e5d17e4aaeb0be186aaef012` | Python `mcp>=2.2,<3` client-side bridge; patterns only |
| mctlhq/projects-mcp | `4ee1c4f733b109b69c59d496e11229cf3c44ab33` (HEAD) | TypeScript `@modelcontextprotocol/server` ^2 |
| mctlhq/mctl-coolify-mcp | `cc4b3562be15be477d3520a2b1ffecb3876767b0` (HEAD) | TypeScript `@modelcontextprotocol/server` ^2 |
| mctlhq/mctl-alice | `02197e684d6c18c99f05c7757cfc358432e36da3` (HEAD) | TypeScript `@modelcontextprotocol/sdk` ^1.32 |
| mctlhq/seerrsense | `da0c5a3a47952ba6eb3e358e1bebd60b5db14f81` (HEAD) | TypeScript `@modelcontextprotocol/server` ^2 |
| mctl-gitops checkout | `6f6bd09c8cfc9fdd1e06602c0efbc136e2646352` (`platform-gitops/`) | issue pin was `786907d`; the checkout is newer and the delta is not observed |

Not read: Glovo and Academy MCP sources (`not observed`); external benchmark
documents (AWS AgentCore Gateway, MCP CIMD blog posts, FastMCP OpenAPI, IBM
Context Forge, Azure APIM MCP, official Go SDK releases): `NOT_RUN`. The G0
spike recorded `modelcontextprotocol/go-sdk v1.8.0` and `mcp-go v1.3.0` as the
latest at 2026-10-25 (`docs/spikes/mcp-gateway-g0.md`, evidence pins). Those
versions were not re-checked.

Deployed state checked:

- `[LIVE-READ] mctl_get_service_status(labs, portfolio)`: Synced/Healthy, image `0.1.61`.
- `[LIVE-READ] mctl_get_service_status(admins, mctl-web)`: Synced/Healthy, image `7.25.1`.
- `[LIVE-READ] mctl_get_resource_usage(labs)`: services 25/25 used (quota is full); memory requests 5184Mi of 7Gi.
- `[LIVE-READ] mctl_get_resource_usage(admins)`: services 9/10 used; memory requests 2032Mi of 3Gi.
- `[GITOPS] services/labs/portfolio/values.yaml`: nginx on 8080. The ingress serves hosts `labs-portfolio.mctl.ai` and `dmitriimashkov.com`, the latter with TLS secret `portfolio-custom-tls`.
- `[GITOPS] services/admins/mctl-web/values.yaml`: nginx. The ingress serves hosts `mctl.ai` and `mctl.ru` with TLS secret `mctl-web-tls`, path `/`.
- `[GITOPS] helm-charts/base-service/templates/ingress.yaml`: `extraIngresses[]` takes its own `hosts`, `path` (default `/`), `pathType` (default `Prefix`) and `tls`, routed to the release's Service. `templates/deployment.yaml:49` has a `checksum/config-maps` annotation over `.Values.configMaps`, so a definition change in a ConfigMap rolls the pod.
- `[GITOPS] helm-charts/base-service/templates/extra-objects.yaml:47-61`: a release cannot add a NetworkPolicy.
- `[GITOPS] tenants/labs/values.yaml:108-111` and `tenants/admins/values.yaml:~90`: `allowClusterEgress: true` and `allowInternetEgress: true`. Network policy alone therefore does not stop an in-cluster or metadata SSRF from these namespaces, so SSRF defence must live in the application.
- `[GITOPS] services/labs/projects-mcp/values.yaml`: a single-replica static-corpus MCP server whose content is baked into the image, behind Cloudflare Access.
- `[GITOPS] services/labs/coolify-mcp/values.yaml`: a separate per-product MCP deployment with its own authorization server.
- mctl-api deployed config (`OAUTH_MCP_RESOURCES`, JWKS, signing mode): `not observed`. mctl-api is not a catalogue service in this checkout.
- Cloudflare Portal configuration: `not observed` (outside `platform-gitops/`).

### Evidence matrix

| Capability | Where it exists today | Coupling | Reuse mode | Security invariants carried | Migration cost |
| --- | --- | --- | --- | --- | --- |
| Stateless Streamable HTTP transport | `[CODE]` mctl-api `internal/mcp/server.go:239-258`. `server.WithStateLess(true)` mints no session id (mctl-api#276). | mcp-go v1.0.0 | Existing dependency (mcp-go). Copy the 20-line builder pattern. | No session affinity; auth context is passed through `WithHTTPContextFunc`. | Low. Upgrading to mcp-go v1.4.x to match telegram needs re-verifying that the stateless option is still present (`NOT_RUN`). |
| Middleware chain: tool filter, tracing, scope, panic recovery, redaction | `[CODE]` mctl-api `server.go:276-320`. `WithToolFilter` is applied on both `tools/list` and `tools/call`. `recoverToolPanic` (`:260`). `redactToolErrors` (`:203`) is innermost. | Methods on mctl-api `*Server`; `redactErrorText` knows `apiURL` | Extract the pattern: a generic redactor that takes a set of upstream base URLs, plus panic recovery, as free functions. | Every error result is redacted; panic values never reach the caller. | Low to medium. mctl-api keeps its own copy until it chooses to adopt. |
| Tool declaration | `[CODE]` mctl-api: imperative `toolX()` functions (about 85). telegram `internal/mcp/tools.go` (about 183 KB) is imperative too, with `descriptors.go` snapshotting `ListTools()` into committed `docs/tool-descriptors*.json`, checked in CI. | Repo-internal | Pattern only. The descriptor-snapshot-as-release-evidence idea maps onto the definition digest. | The snapshot detects unreviewed tool drift. | None. Neither is declarative. |
| Declarative pinned catalog | `[CODE]` telegram `internal/pa/catalog`: committed `pin.json` with allowed tools, schema hash, description hash and annotations per upstream. `Pin.Observe` denies drifted tools, and a failed `tools/list` is an error, not an empty set. | telegram `internal/` | Extract: the closest existing model for `MCPServerDefinition` and drift behaviour. | Drift fails closed; no I/O at runtime. | Medium. It is client-side today and must be inverted to the serving side. |
| CIMD client fetch and validation | `[CODE]` mctl-api `internal/auth/cimd/cimd.go` (633 lines). telegram `internal/oauth/cimd/cimd.go` (829 lines) says it is "ported from mctl-api" and has diverged: path-scoped allowlist entries, a public-suffix guard, a known-client reserve. | Duplicated, `internal/` in both repos | Not needed for S1/S2. For S3 the protected endpoint is a resource server and the authorization server stays mctl-api, so no third CIMD copy is created. | https only, host allowlist, 64 KiB, 10 s, no redirects, cache 30 s to 24 h. | None for this work. Converging the two copies is a separate hygiene item, not in scope. |
| Outbound safe HTTP (SSRF) | `[CODE]` telegram `internal/netsafe/netsafe.go`: public unicast only, IPv4-mapped and NAT64 unwrapped, resolve once then dial the IP literal, socket-control re-check, proxy env ignored, no redirects. telegram `internal/pa/egress/egress.go` (561 lines): https:443 only, required host allowlist, no IP literals, per-purpose timeout and body cap with a hard ceiling (overrides above the ceiling are refused). mctl-api has an older `internal/netsafe`. | `internal/` in both | Extract telegram's netsafe and egress into the shared module. This is the main reuse for the S2 adapter. | DNS-rebinding defence, redirect refusal, size and time caps. | Medium: about 1.2k lines plus tests. The egress doc comment saying "nothing constructs these yet" may be stale. Verify before extracting (`NOT_RUN`). |
| Protected-resource audience and token issuance | `[CODE]` mctl-api `oauth_downstream.go`: `DownstreamResource{Resource, AdminOnly}` parsed from `OAUTH_MCP_RESOURCES`, https only, no collisions, asymmetric signing. Downstreams verify offline through JWKS (line I, `docs/plans/mcp-gateway.md` "Line I: two doors"). `oauth_resource.go` resolves the RFC 8707 resource, else `invalid_target`. | mctl-api authorization server | Existing service. S3 registers one more resource; no new authorization server. | Audience equals the endpoint resource; mctl-api never accepts a downstream token; principal required. | Low, but gated on mctl-api#805/#1062 being live (`not observed`). |
| RFC 9728 protected-resource metadata on a downstream | Line I requires it per downstream (`docs/plans/mcp-gateway.md`). The telegram implementation was not traced in this run. | per server | Small handler in the shared module. | The authorization server listed first stays first (two-door rule). | Low. |
| OpenAPI description | `[CODE]` mctl-api `internal/openapi/embed.go` embeds `openapi.yaml` (OpenAPI 3.0.3, 7774 lines, 142 paths, 80 GET). It is a REST description, not a converter. | mctl-api | Fixture source only: a realistic 3.0.x document for schema-subset tests. Not a target in S2, which uses a synthetic spec. | n/a | None. |
| Compatibility probing | `[CODE]` telegram `internal/mcpprobe`: modern-vs-legacy MCP probe with no silent downgrade. It invokes only tools annotated read-only, and its report type cannot hold secrets. | telegram | Pattern for future acceptance (S1 protocol checks). | No tool output in reports. | Low. |
| Audit, tracing, metrics | `[CODE]` mctl-api `tracingMiddleware`. telegram `recordToolCall` handles audit and metrics. | per repo | Reuse the existing OTel conventions (#411). No new telemetry plane. | Spans carry the tool name and outcome, never arguments or content. | Low. |
| GitOps provisioning | `[GITOPS]` base-service chart: one release per service, `configMaps` with a checksum roll, `extraIngresses` with a path, non-root, NetworkPolicy refused. | platform chart | Existing. One release per endpoint, with the definition in a ConfigMap. | Read-only root FS; pinned image digest; Argo CD sync and rollback by git revert. | Low. Tenant Service quota is the constraint (labs is full). |
| Static content sources | `[CODE]` portfolio `src/data/metrics.json` (generated snapshot with provenance) and `src/data/stack-evidence.json`. mctl-web has only `index.vue` and `privacy/index.vue`, so no product catalog data file was found. | site repos | Snapshot input, copied by digest into the definition bundle. | Public, owner-approved content only. | Low for portfolio. For mctl.ai the catalog content source must come from #349 (`not observed`). |

Stack reality check: the MCP servers in the fleet are not language-homogeneous.
Go with mcp-go: mctl-api v1.0.0, telegram v1.4.0. TypeScript SDK v2:
projects, coolify, seerrsense. TypeScript SDK v1: alice. Python: newton. The
archived mctl-mcp is JS. A Go SDK therefore helps only Go servers; this
proposal does not assume the TypeScript servers would migrate.

Routing reality check: both candidate hosts are static nginx sites with no
`/mcp` location (`[CODE]` portfolio `nginx.conf`, mctl-web `app/pages/`). Adding
MCP inside them would put a server runtime into a static image. The archived
mctl-mcp README links to `https://mctl.ai/mcp`, which serves nothing today. A
public catalog there would change what that legacy link returns, so it is an
onboarding-collision risk to resolve (requirements.md, Open questions).

### Relationship to existing decisions in this repo

- `docs/plans/mcp-gateway.md` D6 (2026-11-15): the aggregation gateway is
  deferred. Line I ("two doors") makes each server verify mctl-api tokens for
  its own audience. This design adds endpoints that follow line I and does not
  touch G1-G5 or the trigger to resume them.
- `roadmap/epics/mcp-gateway.yaml`: `i0-resource-registry` (mctl-api#1062) is
  the dependency for any S3 protected endpoint.
- #393 owns the Cloudflare Portal at `mcp.mctl.ai` as enterprise routing. The
  endpoints proposed here are independent of it and are not added to the
  Portal by this work.


