# Design: issue-450-spike-architecture-declarative-mcp-runti

Spike report for mctlhq/.github#450 (parent #393). Research and design only.
Evidence tags: `[CODE]` read-only source inspection at the pinned SHA, `[GITOPS]`
read of the mctl-gitops checkout, `[LIVE-READ]` read-only mctl MCP tool call,
`[DOC]` issue/plan text, `NOT_RUN` a claim not exercised by this run,
`not observed` a source this run could not read. No code was executed, no
endpoint was called other than read-only mctl MCP tools, and nothing outside
`$PROPOSAL_DIR` was written. Security-sensitive details are kept at the level
of architecture (which control exists, where), not exploit-level findings.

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

## Proposed solution

### Decision: `SHARED_SDK` (with one thin catalog binary as its first consumer)

Recommend a small shared Go module, `mcpdecl`. It loads a versioned
`MCPServerDefinition`, validates it, builds a stateless mcp-go server that
exposes exactly the declared tools, and (from S2) calls fixed upstreams through
an extracted netsafe/egress client. A thin `cmd/mcp-catalog` main in the same
module is the first consumer. It is deployed once per endpoint through the
existing base-service chart, with the definition and snapshot in a ConfigMap.

Why `SHARED_SDK` and not the alternatives:

- `REUSE_SITE_HANDLERS` fails on evidence. Both sites are static nginx images,
  and the Go primitives that would be needed live in `internal/` packages that
  cannot be imported across repositories.
- `BOUNDED_TARGET_RUNTIME` (a configurable target-serving binary as a product)
  is premature. Nothing in this run proved the OpenAPI adapter (S2 is
  `NOT_RUN`), and only two static endpoints are in demand. The binary exists
  only as the SDK's reference consumer. It is promoted to a "runtime" only if
  S2 acceptance passes and a third endpoint appears.
- `DEFER` is not warranted. S1 is small, uses only existing deployment
  machinery, and is the cheapest way to get the real protocol evidence that
  this spike lacks.

Counterarguments recorded:

1. A new module is a new ownership surface. Mitigation: host it in an existing
   repository. The preferred host is mctl-telegram, which holds the newest
   netsafe/egress/catalog code and mcp-go v1.4.0, as a public `pkg/mcpdecl`
   plus `cmd/mcp-catalog`. The alternative is mctl-api `pkg/`. Neither adds a
   repository. The owner chooses (requirements.md, Open questions).
2. Two static catalogs could be served by a 50-line handler each. True, but
   each copy would re-implement tool allowlisting, redaction and limits.
   Option A's duplication cost appears exactly when S2 arrives.
3. The TypeScript servers gain nothing. Accepted: this work makes no claim
   about them.

### Architecture

```
                 (no Cloudflare Portal; Cloudflare DNS/TLS/WAF optional)
 MCP client ──HTTPS──> Traefik ingress
                         │ host dmitriimashkov.com, path /mcp (extraIngresses, Prefix)
                         │ host mctl.ai,           path /mcp (pending routing decision)
                         ▼
          ┌─────────── per-endpoint Deployment (base-service, 1 replica) ───────────┐
          │ cmd/mcp-catalog                                                         │
          │  ├ load /etc/mcpdecl/definition.yaml  (ConfigMap, checksum-rolled)       │
          │  ├ verify contentDigest / spec digest  ── mismatch => refuse to start    │
          │  ├ mcp-go StreamableHTTP, WithStateLess(true)                            │
          │  ├ middleware: host check → tool allowlist filter → tracing → limits     │
          │  │            → panic recovery → redaction (innermost)                  │
          │  ├ S1: static resolver over pinned snapshot (no egress)                  │
          │  ├ S2: openapi target adapter → egress client (netsafe, allowlist,       │
          │  │      no redirects, size/time caps) → fixed upstream base URL           │
          │  └ S3: bearer verifier (mctl-api JWKS, iss, aud == own resource, scope)  │
          └─────────────────────────────────────────────────────────────────────────┘
 Existing site Deployments (portfolio nginx, mctl-web nginx) keep path "/" unchanged.
 mctl-api: authorization server and resource registry (S3 only, OAUTH_MCP_RESOURCES).
```

Traefik routes the longer `/mcp` prefix to the catalog release, and every other
path keeps hitting the site. Whether the extra ingress may reference the
existing TLS secret without a second cert-manager order is `NOT_RUN`. The
safe default is no cert-manager annotation on the extra ingress, with the same
`secretName` in the same namespace.

### MCPServerDefinition (v1alpha1, sample)

```yaml
apiVersion: mcpdecl.mctl.ai/v1alpha1   # versioned schema, not a CRD; a file in a ConfigMap
kind: MCPServerDefinition
metadata:
  name: portfolio-catalog
  owner: labs                           # tenant that owns the release
  revision: 3                           # monotonically increasing; rollback = git revert
spec:
  endpoint:
    resource: https://dmitriimashkov.com/mcp   # identity; for S3 also the token audience
    hosts: [dmitriimashkov.com]                # any other Host header => 404, no tool list
  auth:
    mode: anonymous                     # anonymous | mctl-bearer (S3)
    # mctl-bearer: { issuer: https://api.mctl.ai, requiredScopes: [catalog:read] }
  content:
    snapshot: snapshot.json             # file in the same ConfigMap
    digest: sha256:<64 hex>             # must match at load; mismatch => refuse to start
    approvedBy: <owner principal>       # provenance, checked in review, not at runtime
    sourceRef: mctlhq/portfolio@c6a44ff5:src/data/metrics.json
  limits:
    maxResponseBytes: 262144
    maxItemsPerPage: 50
    callTimeout: 5s
  tools:
    - id: portfolio_list_projects       # stable name; renaming is a new tool
      effect: read                      # read only in S1/S2; GET or annotations alone are not authorization
      description: List public projects with their evidence links.
      inputSchema:                      # JSON Schema subset: object, string, integer, enum, maxLength
        type: object
        properties:
          cursor: { type: string, maxLength: 128 }
        additionalProperties: false
      source: { kind: static, select: "$.repos" }
    - id: portfolio_get_project
      effect: read
      inputSchema:
        type: object
        required: [name]
        properties: { name: { type: string, pattern: "^[a-z0-9-]{1,64}$" } }
        additionalProperties: false
      source: { kind: static, select: "$.repos[?(@.name==$name)]" }
  # S2 only:
  targets:
    - ref: synthetic-catalog-api
      baseURL: https://catalog.example.invalid     # fixed; https:443; no IP literal
      spec: { digest: "sha256:<64 hex>", openapi: "3.0.3", version: "1.2.0" }
      operations: [listItems, getItem]             # explicit allowlist of operationIds
      outboundAuth: { kind: none }                 # or { kind: secretRef, name: ..., header: ... }; never the inbound token
provenance:
  generatedBy: mcpdecl-lower@<sha>      # S2: lowering tool that froze operations into tools
  reviewedIn: mctlhq/mctl-gitops#<pr>
```

Rules:

- Tools are explicit: each has an id, an effect, an `inputSchema` drawn from a
  documented JSON Schema subset, and a `source`.
- There is no dynamic target URL, no caller-supplied host, header or path, and
  no unreviewed code.
- `effect` other than `read` is refused by the S1/S2 loader.

### OpenAPI handling (S2): lower at review time, interpret nothing at runtime

| Approach | Verdict |
| --- | --- |
| Compile-time code generation into Go | Rejected. It needs a build per spec change and makes the image the policy. |
| Runtime interpretation of an arbitrary OpenAPI document | Rejected. The attack surface is the full spec grammar (`$ref`, polymorphism, serialization styles), and drift is silent. |
| **Reviewed lowering plus a bounded adapter** (recommended) | An offline `mcpdecl lower` step reads a pinned spec and emits explicit `tools[]` entries for the allowlisted `operationId`s into the definition, which is reviewed in a gitops PR. At runtime the adapter only maps declared parameters to path/query, calls the fixed base URL, and maps the JSON response to structured content. This is the serving-side mirror of telegram's `pa/catalog` pin. |

Supported subset in S2:

- OpenAPI 3.0.x and 3.1.x documents, GET only.
- Parameters: `in: path|query` with `style: form|simple` and `explode` default; primitive `string`, `integer`, `boolean`; `enum`.
- Responses: a single `200` `application/json` response.
- Local `#/components/schemas` `$ref`s, resolved at lowering time.

Unsupported, and refused at lowering:

- Remote `$ref`s.
- Header, cookie or body parameters.
- `deepObject` and `pipeDelimited` styles.
- `oneOf`/`anyOf` in parameters.
- Callbacks and webhooks.
- Non-JSON media.
- Security schemes other than none or a static API key from a secretRef.

Schema drift:

- The runtime never fetches the spec.
- If the upstream returns a body that fails the declared response subset, the call fails with a redacted error.
- Re-lowering against a new spec digest is a new gitops PR.

### Identity (S3)

- An anonymous public catalog needs no OAuth.
- A protected endpoint is a resource server only. mctl-api remains the authorization server. mctl-api already serves CIMD (mctl-api#375) and DCR, so CIMD-first is inherited from the authorization server; the compatibility fallback is mctl-api's existing DCR. This proposal adds no decision beyond that.
- The endpoint publishes RFC 9728 metadata naming `https://api.mctl.ai`. It verifies tokens offline through JWKS with exact issuer, `aud ==` its own resource, and the scope intersection.
- It is registered as one more `OAUTH_MCP_RESOURCES` entry (`oauth_downstream.go`).
- CIMD identifies the client and is not authorization.
- Outbound credentials come only from a Vault/ExternalSecret `secretRef`. The inbound token is never forwarded.

### Hosting assessment (S4)

Workload assumptions (all `NOT_RUN`):

- Fewer than 10 requests per minute per endpoint.
- Snapshot under 1 MiB.
- One replica at 25m CPU / 48Mi requests and 200m / 128Mi limits.
- The cluster is reported at 60-73 % memory with no new nodes (`docs/plans/mcp-gateway.md`).

| Slice | What | Incremental engineer-days | Infra per endpoint/month | Main dependency | Uncertainty / support |
| --- | --- | --- | --- | --- | --- |
| S1 static | `mcpdecl` loader + validator, static resolver, stateless server, middleware, `cmd/mcp-catalog`, two gitops releases | 6-9 | about 48Mi of shared node memory, marginal (< 1 USD equivalent, `NOT_RUN`) | Service quota: labs is full; content approval; mctl.ai routing | Low |
| S2 adapter | Extract netsafe/egress, `mcpdecl lower`, adapter, synthetic fixtures | 8-12 | Same, plus upstream cost of the target | Extraction from telegram `internal/` | Medium (schema subset edge cases) |
| S3 protected | JWKS verifier, RFC 9728 metadata, resource registration | 5-8 | Same | mctl-api#805, #1062 live (`not observed`) | Medium |
| S4 managed (operator-provisioned) | Template a release per request through the existing deploy path; runbook for domain, TLS, rollback, deletion | 3-5 once, then about 0.5 per endpoint | Same | Quota per tenant | Low to medium; operator support only |
| S4 self-service | Tenant-authored definitions with validation admission, domain-ownership proof, abuse handling, quotas/metering, deletion, support | 25-45 | Same plus abuse-handling overhead | #412 identity, commerce epics, domain verification | High. Not justified now. |
| Pooled runtime (optional) | One multi-tenant deployment serving many definitions | 15-25 beyond S2 | Lower per endpoint | Cross-tenant cache/resource isolation proofs | High: the blast radius crosses tenants |

Rollout and rollback:

- Each endpoint is one base-service release.
- A definition change is a ConfigMap change, which changes the checksum and rolls the pod.
- Rollback is a git revert, which Argo CD syncs.
- Removal deletes the release; the site's `/` route is untouched.
- The image is pinned by digest as other services are.

### Exact minimal next slice (needs a separate owner GO)

S1a is fixtures only:

- `mcpdecl` with the v1alpha1 schema, the loader/validator and the static resolver.
- `cmd/mcp-catalog`.
- Two local fixture definitions (portfolio, mctl-product) exercised by in-process protocol tests.

S1a deploys nothing. S1b (gitops releases) is a separate GO after the routing,
quota and content questions are answered.

Is a new platform epic justified? No. S1a is one issue under #393. An epic is
reconsidered only after S2 acceptance passes and at least a third endpoint is
requested. S5 (gateway) stays with #236 under its existing resume trigger.

## Alternatives

- **A. Site-specific handlers with shared content contracts.** Dropped. Both
  sites are static nginx images, and the reusable Go controls are `internal/`
  in two repos. Each site would duplicate allowlisting, limits and redaction.
  It remains viable for a site that already runs an MCP server.
- **C. Pooled multi-tenant runtime.** Dropped for now. It saves pods but needs
  cross-tenant cache, resource and host isolation proofs, and one bug exposes
  every tenant. The cost and risk matrix shows a self-service market that does
  not exist yet.
- **D. Extend the #236 aggregation gateway.** Dropped. D6 defers it, and the
  issue asks for no aggregation; adding endpoints there would re-open G1-G5
  without its trigger.
- **Adopt an external OpenAPI-to-MCP product** (FastMCP OpenAPI, IBM Context
  Forge, Azure APIM MCP, AWS AgentCore Gateway). Not selected, and not
  rejected on evidence either: their schema subsets, licences and outbound
  credential models were `NOT_RUN` in this run. Task 2 in tasks.md pins them before
  S2 starts. FastMCP is Python and the in-house fleet's Go controls would not
  carry over. Managed gateways move hosting and identity off the platform.

## Platform impact

- Migrations: none in this run. S1 adds new releases and changes no existing
  service; the site releases keep path `/`.
- Backward compatibility:
  - `api.mctl.ai/mcp`, the Cloudflare Portal at `mcp.mctl.ai` and the line I
    downstream doors are unchanged.
  - `mctl.ai/mcp` currently serves nothing, but a legacy README points there.
    That collision is to be resolved before S1b.
- Resource impact:
  - About 48Mi of requests per endpoint.
  - labs Service quota is 25/25, so S1b needs a quota change or another tenant.
  - admins has one free Service slot.
- Risks and mitigations:
  - SSRF from a namespace with cluster egress: no egress in S1. S2 allows the
    extracted netsafe client only, and the loader refuses a definition without
    an allowlisted https host.
  - Content leak:
    - The snapshot is digest-pinned and owner-approved.
    - There are no private GitHub reads at runtime.
    - The snapshot is reviewed in a gitops PR.
  - Divergent copies: the shared module is the single copy of the extracted
    netsafe/egress code. Migrating telegram and mctl-api onto it is optional
    and not in this scope.
  - Drift between the spec and the upstream: the run fails closed with redacted
    errors.
  - TLS secret sharing between two ingresses: verify in S1b (`NOT_RUN`).
  - Abuse of public endpoints: Cloudflare WAF and rate limiting are optional.
    The server enforces response-size caps, pagination limits, no fan-out and
    zero model calls.

## Amendment for independent review (2026-12-02) — revised candidate and MP0 invariants

This delta supersedes the report's earlier rejection of a new epic and the per-endpoint-only long-term recommendation. #451 is planning-only; SHARED_SDK remains a candidate, not a settled dependency or source-location choice. Two local catalog processes for S1a do not prove tenancy or authorize the shared platform.

| Slice | Revised boundary | Evidence / estimate |
| --- | --- | --- |
| S1a / MP1 | Minimal static resolver with explicit typed selectors, no general JSONPath expression language; two disjoint synthetic snapshots, 1–2 tools per catalog, protocol tests, no network egress or model calls. | NOT_RUN; original S1 6–9 days included deployment and is not an S1a estimate. |
| S1b | Separate approved portfolio preview, then second catalog only after verified routing, quotas, TLS, snapshot/disclosure review. | NOT_RUN |
| MP2a | Thin shared stateless core for two synthetic tenants; trusted ingress route binding to tenant/endpoint/revision, tenant-keyed caches, baseline quotas, concurrency, immutable PostgreSQL revision candidates and atomic CAS. LISTEN/NOTIFY is a hint, with authoritative reconciliation, bounded staleness and tested pooler behavior. Establish independent default-deny egress boundary before HTTP adapters. | NOT_RUN; re-estimate separately |
| MP2b | Only after MP2a: fixed approved upstream, post-DNS and connected IPv4/IPv6 verification, redirect deny, private/cluster/node/link-local/CGNAT deny, time/size/concurrency bounds, explicit operation IDs. | NOT_RUN; re-estimate separately |
| MP2c | Deterministic bounded output projection, structuredContent/outputSchema, null/missing/incomplete semantics and safe errors. | NOT_RUN; re-estimate separately |
| MP3a / MP3b | Existing AS, exact canonical resource/audience and issuer validation; principal, tenant, client, scope and current grant/revocation enforced separately; no inbound token forwarded. Separate Vault service credentials from per-user downstream OAuth. | NOT_RUN; verify actual identity/egress controls, re-estimate separately |
| MP5 | Hardening, scaling and measured TCO, not a multi-tenant rewrite. | NOT_RUN; re-estimate separately |

Application-level netsafe is not a substitute for the independent network boundary. Inspect actual k3s CNI and PA egress and compare proxy vs equivalent verified enforcement. Tenant-scoped redacted debug/audit starts at MP2a; no raw payloads or credential-bearing URLs. Forgejo vs private GitHub remains a candidate subject to #1169 evidence. No source migration or production changes.

Independent review must re-pin current source revisions and verify evidence matrix rows, compare simpler site handlers and existing Go SDKs, verify external release/licence/schema/credential claims with sources, and provide explicit scoped estimates/counterarguments. The original NOT_RUN values remain; no benchmark or live probe was performed by this amendment. Do not treat the unverified cost numbers as measured capacity.
