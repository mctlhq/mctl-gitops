# Design: issue-450-spike-architecture-declarative-mcp-runti

Spike report for mctlhq/.github#450 (parent #393). Research and design only.

Evidence tags:

- `[CODE]` read-only source inspection at the pinned SHA.
- `[GITOPS]` read of the mctl-gitops tree.
- `[LIVE-READ]` a read-only mctl MCP tool call (2026-12-01 run only).
- `[DOC]` issue or plan text.
- `[EXT]` public external documentation or release metadata. Documentation
  only; nothing was run.
- `NOT_RUN` a claim not exercised.
- `not observed` a source that could not be read.

Review status per evidence row comes from the independent review of 2026-12-06
(Codex read sources at the pins; Antigravity checked consistency only) and
from this revision's own spot-checks on 2026-12-07:

- `CONFIRMED`: the source says what the row claims.
- `CORRECTED`: the source contradicts part of the original claim, and the row
  now states what the source says.

No code was executed and no endpoint was called by this revision.
Security-sensitive details stay at the level of architecture: which control
exists and where, not exploit-level findings.

## Current state

### Evidence pins (read 2026-12-01; deltas to current main recorded 2026-12-07)

| Repository | SHA read | Main on 2026-12-07 | Change since the pin in the cited paths | Used for |
| --- | --- | --- | --- | --- |
| mctlhq/.github | `3818e531a2a733b11f5f12f3c3b39ce2d1e7a228` | `a73d539d` | `AGENTS.md` only: two lines indexing an unrelated spike | `docs/plans/mcp-gateway.md`, `docs/spikes/mcp-gateway-g0.md`, `roadmap/epics/mcp-gateway.yaml`, `AGENTS.md` |
| mctlhq/mctl-api | `6655fe204903aa05ebf74a99b83889161240c3c5` (issue pin) | `9e8bc2ba` | `internal/mcp/server.go` adds an isolated Connect registry; `internal/auth/oauth_resource.go` admits the Connect resource; `go.mod` bumps, with mcp-go still v1.0.0; `internal/openapi/openapi.yaml` grows from 142 paths (80 GET) to 166 (91 GET); JWT verification gains a Connect audience case that must be exact (`9e8bc2ba:internal/auth/oauth_server.go:2553-2590`). Cited rows otherwise unchanged; line numbers below are at the pin. | `internal/mcp/*`, `internal/auth/{cimd/,oauth_resource.go,oauth_downstream.go}`, `internal/api/oauth_handlers.go`, `internal/openapi/*`, `go.mod` |
| mctlhq/mctl-telegram | `e8dd948e35938ba0a44c1bc82818b6d906065e03` (issue pin) | `fe763053` | `cmd/server/pa_tools.go` moved, with the discovery caller now at `fe763053:internal/paserver/pa_tools.go:57`; `internal/oauth/cimd/` gains stale-if-error; `go.mod` bumps, with mcp-go still v1.4.0; `internal/pa/connector/mcpclient.go` (cited) adds list retries and `.github/workflows/build.yml` (cited) shards CI. `internal/netsafe`, `internal/pa/{egress,catalog}`, `internal/mcp/record.go` and `internal/mcp/descriptors.go` unchanged. | `internal/mcp/*`, `internal/oauth/cimd/`, `internal/netsafe/`, `internal/pa/*`, `internal/mcpprobe/`, `go.mod` |
| mctlhq/portfolio | `c6a44ff5e5fbfa93a6ad870eae995fadb469abf4` | `409fda2` | `src/data/metrics.json` regenerated (snapshot data; expected) | `src/data/metrics.json`, `src/data/stack-evidence.json`, `nginx.conf` |
| mctlhq/mctl-web | `e5d77fc36cc209551ee5f88493614ad491e2b384` | `18dc184` | `nuxt.config.ts` adds one CSP host; no new page | `app/pages/`, `nuxt.config.ts` |
| mctlhq/mctl-mcp | `dee1edf00123cbf7a5f97d8f420066c18cb3720c` | archived | n/a | archived JS stdio/SSE server; README link to `https://mctl.ai/mcp` |
| mctlhq/newton-mcp-gateway | `03d19c2038ce61a4e5d17e4aaeb0be186aaef012` | not re-read | n/a | Python `mcp>=2.2,<3`; patterns only |
| mctlhq/projects-mcp | `4ee1c4f733b109b69c59d496e11229cf3c44ab33` | not re-read | n/a | TypeScript `@modelcontextprotocol/server` ^2 |
| mctlhq/mctl-coolify-mcp | `cc4b3562be15be477d3520a2b1ffecb3876767b0` | not re-read | n/a | TypeScript `@modelcontextprotocol/server` ^2 |
| mctlhq/mctl-alice | `02197e684d6c18c99f05c7757cfc358432e36da3` | not re-read | n/a | TypeScript `@modelcontextprotocol/sdk` ^1.32 |
| mctlhq/seerrsense | `da0c5a3a47952ba6eb3e358e1bebd60b5db14f81` | not re-read | n/a | TypeScript `@modelcontextprotocol/server` ^2 |
| mctl-gitops | `6f6bd09c8cfc9fdd1e06602c0efbc136e2646352` (issue pin `786907d`) | `9cefa57c` | `786907d..6f6bd09` under `platform-gitops/`: one unrelated file (`services/admins/mctl-design/values.yaml`). `6f6bd09..9cefa57c` in cited files: `tenants/labs/values.yaml` (Service quota 25 to 50), `services/labs/portfolio/values.yaml` (image tag and digest), `docs/runbooks/in-cluster-service-discovery.md` (added) and `docs/runbooks/zitadel.md` (+5 lines; `:39` unchanged). The 2026-12-07 revisions were reviewed at `5f38d153`. | base-service and tenant charts, tenant and service values, runbooks |

Not read: Academy MCP sources and the standalone hosted-service MCP sources
(`not observed`). All rows are desired state in git or source at a SHA. The
only live state is the `[LIVE-READ]` lines below, taken on 2026-12-01.

Deployed state checked (2026-12-01):

- `[LIVE-READ] mctl_get_service_status(labs, portfolio)`: Synced/Healthy, image `0.1.61`.
- `[LIVE-READ] mctl_get_service_status(admins, mctl-web)`: Synced/Healthy, image `7.25.1`.
- `[LIVE-READ] mctl_get_resource_usage(labs)`: services 25/25 used; memory requests 5184Mi of 7Gi.
  - Since then the desired quota is 50: `[GITOPS] platform-gitops/tenants/labs/values.yaml:96-104` at `9cefa57c`.
  - Live usage after that change: `not observed`.
- `[LIVE-READ] mctl_get_resource_usage(admins)`: services 9/10 used; memory requests 2032Mi of 3Gi.

Desired state in gitops:

- `[GITOPS] services/labs/portfolio/values.yaml`: nginx on 8080. The ingress serves hosts `labs-portfolio.mctl.ai` and `dmitriimashkov.com`, the latter with TLS secret `portfolio-custom-tls`.
- `[GITOPS] services/admins/mctl-web/values.yaml`: nginx. The ingress serves hosts `mctl.ai` and `mctl.ru` with TLS secret `mctl-web-tls`, path `/`.
- mctl-api deployed config (`OAUTH_MCP_RESOURCES`, JWKS, signing mode): `not observed`.
- Cloudflare Portal configuration: `not observed`.

### Evidence matrix

Paths are relative to the named repository at the pinned SHA from the table
above; for mctl-gitops, to `platform-gitops/` at `6f6bd09` unless stated.
mctl-gitops `docs/` paths (runbooks, ADRs) are relative to the repository root.

| Capability | Evidence | Tests | Review status | Reuse mode | Security invariant carried / caveat |
| --- | --- | --- | --- | --- | --- |
| Stateless Streamable HTTP | `[CODE]` mctl-api `internal/mcp/server.go:239-259` (`server.WithStateLess(true)`, mctl-api#276; `:259` at main). mcp-go v1.4.0 keeps the option: mctl-telegram `internal/glovo/facade/facade.go:106`. | mctl-api `internal/mcp/stateless_test.go:17` | CONFIRMED | Existing dependency (an SDK option) | No session affinity. Parity in mcp-go v1.7.0 and the official Go SDK v1.9.0: `NOT_RUN` (S1a compares both). |
| Tool filter, middleware order, panic recovery | `[CODE]` mctl-api `internal/mcp/server.go:276-320`: `WithToolFilter` (`:288`) applies to `tools/list` and `tools/call`; `recoverToolPanic` (`:260-264`); `redactToolErrors` (`:203`) innermost. | mctl-api `internal/mcp/owner_tools_test.go:124` | CONFIRMED (filter, order, recovery) | Pattern only | A hidden tool is also not callable. |
| Error redaction | `[CODE]` mctl-api `internal/mcp/server.go:203` rewrites handler errors and textual error content. `:264` logs the recovered panic value with `fmt.Sprint(r)` (`:277` at main). mctl-telegram `internal/mcp/record.go:259-272` logs the panic value (`:267`) and a stack. It keeps both out of the client response and the audit row. | none cited | CORRECTED: redaction is not universal, and panic values reach the process log | Pattern only; do not copy the panic logging | The new runtime needs typed errors, and allowlisted metadata in every sink other than a successful result (Redaction section). |
| Tool declaration and schema validation | `[CODE]` mctl-api: imperative registration (`internal/mcp/server.go:597`, about 85 tools). mctl-telegram: imperative, with `internal/mcp/descriptors.go:36` snapshotting `ListTools()` into committed descriptor files. A JSON Schema compiler is already in use in mctl-api: `internal/automation/contract/schema.go:149`. | mctl-telegram `internal/mcp/descriptors_test.go:25` (`TestToolDescriptorsSnapshotMatchesRegistry`); CI `.github/workflows/build.yml:84` checks the snapshot | CONFIRMED; the validator candidate was missing from the original | Pattern; candidate validator dependency | The snapshot detects unreviewed tool drift. |
| Declarative pinned catalog | `[CODE]` mctl-telegram `internal/pa/catalog/surface.go:104`: allowed tools, schema and description hashes per upstream; drifted tools denied. A failed `tools/list` is an error, not an empty set (`internal/pa/connector/mcpclient.go:177`). | not cited | CONFIRMED: a pure comparison after the caller's fetch | Pattern for the definition digest and drift handling | Drift fails closed; no I/O in the comparison. |
| CIMD client fetch and validation | `[CODE]` mctl-api `internal/auth/cimd/cimd.go:57`. mctl-telegram `internal/oauth/cimd/cimd.go:62,240,305,580`: ported from mctl-api and diverged (path-scoped allowlist, public-suffix guard, known-client reserve); changed again after the pin. | not cited | CONFIRMED | Not needed: client registration stays in the authorization server | No third CIMD copy. |
| Outbound safe HTTP (application layer) | `[CODE]` mctl-telegram `internal/netsafe/netsafe.go:164`: public unicast only, IPv4-mapped and NAT64 unwrapped, resolve once and dial the checked IP literal. `internal/pa/egress/egress.go`: https:443 only, required host allowlist, per-purpose time and body caps with ceilings (`:219`), checked dial (`:373`). | not cited | CORRECTED in two places (see caveat) | Extract or wrap for MP2b, as defence in depth only | Redirects: discovery follows up to `MaxDiscoveryHops` hops, each re-checked (`egress.go:34-36`); every other purpose refuses them. The package comment at `egress.go:48` ("nothing in the runtime constructs these") is stale: runtime callers at the pin include `cmd/server/pa_tools.go:57` (`internal/paserver/pa_tools.go:57` at `fe763053`), `internal/pa/connector/mcpclient.go:94`, `internal/pa/linking/oauthclient.go:75,81` and `internal/pa/output/sender.go:129`. This is not a network boundary. |
| Network enforcement point | `[GITOPS]` CNI is flannel with kube-router; NetworkPolicy matches by IP only (`docs/runbooks/mctl-agents-egress.md:3-6` at `9cefa57c`). Tenant egress rules: `helm-charts/tenant/templates/networkpolicy.yaml:55-151`. A base-service release cannot add a NetworkPolicy, and platform-owned policies belong in the bootstrap chart (`helm-charts/base-service/templates/extra-objects.yaml:47-61`). Hostname-allowlist precedent: the Squid forward proxy `agent-egress-proxy` in namespace `mctl-agents-egress` (mctl-gitops#2159/#2161, mctl-agents#807 gap G1). Its allowlist and enforcement stages have not started (`mctl-agents-egress.md:15-18`). | none | added 2026-12-07 | Reuse the pattern (platform policy plus proxy) | Tenant policies are additive. A namespace that renders `allowClusterEgress` or `allowInternetEgress` (labs: `tenants/labs/values.yaml:110-111`; admins: `tenants/admins/values.yaml:90-91`) cannot be narrowed by another policy. An egress-controlled runtime therefore cannot live there. |
| Protected-resource audience and token issuance | `[CODE]` mctl-api `internal/auth/oauth_downstream.go:75,135`: `DownstreamResource{Resource, AdminOnly}` from `OAUTH_MCP_RESOURCES`, https only, no collisions, asymmetric signing. `internal/auth/oauth_resource.go:47` resolves the RFC 8707 resource, else `invalid_target`. | `internal/auth/oauth_downstream_test.go:224` (mctl-api refuses a downstream token) | CONFIRMED | Existing service: one registry entry per protected endpoint | Registry state: I0 slice 1 (mctl-api#1064) shipped in 4.161.0 with an empty registry, and the epic is paused (`.github` `roadmap/epics/mcp-gateway.yaml:16-18`). Deployed registry: `not observed`. |
| Authorization server identity and scopes | `[CODE]` mctl-api `internal/api/oauth_handlers.go:63-64`: `oauthScope = "mctl"` is the only scope issued or advertised. `:77-79`: `issuer` is `OAuthServer.BaseURL`. `:83`: RFC 7009 revocation endpoint; `:618`: it revokes refresh tokens only, and access tokens stay valid stateless JWTs until they expire. `:607`: `scope` appears in the token response. `internal/auth/oauth_server.go:2364-2401`: the access-token payload (`jwtPayload`) has no `scope` claim. No introspection endpoint was found at the pin. ZITADEL's OIDC issuer is `https://auth.mctl.ai` (`[GITOPS] docs/runbooks/zitadel.md:39`). | not cited | added 2026-12-07; CORRECTED after the task 1 review: scope and revocation are not visible in the access token | Existing service | Two different issuers. Protected MCP endpoints accept only the MCTL authorization server's issuer. A resource server cannot check scope or revocation from the token alone (Identity and credentials). |
| RFC 9728 protected-resource metadata | `[DOC]` `.github` `docs/plans/mcp-gateway.md:392` (line I requires it per downstream). `[CODE]` mctl-telegram `cmd/server/main.go:1584` (`protectedResource` handler). | not cited | CONFIRMED | Small handler | The authorization server listed first stays first (two-door rule). |
| OpenAPI description | `[CODE]` mctl-api `internal/openapi/embed.go:19` embeds `internal/openapi/openapi.yaml` (OpenAPI 3.0.3, 142 paths and 80 GET at the pin; 166 and 91 at `9e8bc2b`). It is a REST description, not a converter. | n/a | CONFIRMED | Fixture source only | n/a |
| Compatibility probing | `[CODE]` mctl-telegram `internal/mcpprobe/run.go:44` (explicit modes, no silent downgrade), `readonly.go:52` (only tools annotated read-only are invoked), `report.go:62-70`. | `report_test.go` reflection guard (`report.go:65`) | CORRECTED: the report type has no field for raw bodies, but twelve fields carry server-chosen text, so "cannot hold secrets" was too strong | Pattern for protocol acceptance checks | Shape guarantee, not a content guarantee. |
| Audit, tracing, metrics | `[CODE]` mctl-api `internal/mcp/tracing.go:56` (typed spans). mctl-telegram `internal/mcp/record.go:248-272` (`recordToolCall`, audit and metrics). | not cited | CONFIRMED / CORRECTED (raw panic logging, see Error redaction) | Reuse OTel conventions (#411); no new telemetry plane | Spans carry tool name and outcome. |
| GitOps provisioning | `[GITOPS]` base-service: `templates/deployment.yaml:49` (`checksum/config-maps`), `templates/ingress.yaml:58` (`extraIngresses` with own hosts, path, pathType and TLS), `templates/extra-objects.yaml:47-61` (NetworkPolicy refused), `values.yaml:9-10` (tag required, digest optional). | chart render in CI (`validate`) | CONFIRMED | Existing, for S1b only | Read-only root FS. Rollback by git revert. |
| Static content sources | `[CODE]` portfolio `src/data/metrics.json:2` (generated snapshot with provenance), `src/data/stack-evidence.json:3`, `nginx.conf:56`. mctl-web `nuxt.config.ts:9`, pages `index.vue` and `privacy/index.vue` only. mctl-mcp `README.md:11` links `https://mctl.ai/mcp`. | n/a | CONFIRMED; live route and content approval unobservable | Snapshot input, copied by digest | Public, owner-approved content only. The product catalog source must come from #349 (`not observed`). |
| Fleet languages | `[CODE]` TypeScript: projects-mcp `package.json:18` (corpus baked into the image, `Dockerfile:26`), mctl-coolify-mcp `package.json:78`, mctl-alice `package.json:35`, seerrsense `package.json:28`. Python: newton-mcp-gateway `pyproject.toml:9`, which also serves MCP (`src/newton_mcp/server.py:55`). | n/a | CONFIRMED / CORRECTED (newton serves MCP; it is not only a client-side bridge) | n/a | A Go SDK helps only Go servers. |

Stack reality check. The fleet's MCP servers are not language-homogeneous:

- Go with mcp-go: mctl-api (v1.0.0) and mctl-telegram (v1.4.0). Both are
  unchanged at current main. The latest release is v1.7.0.
- TypeScript SDK v2: projects, coolify, seerrsense.
- TypeScript SDK v1: alice.
- Python: newton.
- JS: the archived mctl-mcp.

This proposal does not assume the TypeScript or Python servers would migrate.

Routing reality check. Both candidate hosts are static nginx sites with no
`/mcp` location. A Go server cannot be embedded in those images.

The archived mctl-mcp README links `https://mctl.ai/mcp`. mctl-web at the pin
has no page there; what the live path returns is `not observed`. A public
catalog there would change what that legacy link returns. Task 3
(2026-12-07) resolved this: the product catalog takes another path on that
host, and S1b-2 moves the legacy link to `https://api.mctl.ai/mcp`.

### Relationship to existing decisions

- `docs/plans/mcp-gateway.md` D6 (2026-11-15) defers the aggregation gateway.
  Line I ("two doors") makes each server verify mctl-api tokens for its own
  audience. This design adds endpoints that follow line I. It does not touch
  G1-G5, I1-I5, or the triggers that resume them.
- `roadmap/epics/mcp-gateway.yaml`: `i0-resource-registry` (mctl-api#1062) is a
  dependency of MP3a, and mctl-api#805 is a protected-stage dependency.
- #393 owns the Cloudflare Portal at `mcp.mctl.ai` as enterprise routing. The
  endpoints here are independent of it and are not added to it.
- #451 (owner, 2026-12-01) sets the destination: a shared multi-tenant
  runtime, reached through MP1-MP5. The MP0 addendum on #450 sets the binding
  invariants. This revision adopts both. Its earlier conclusions are withdrawn:
  "no new epic" and "pooled runtime dropped".
- The Edge Independence rule (mctl-gitops
  `docs/adr/0005-edge-independence.md:41-65` at `5f38d153`; allowlist
  enforced by mctl-gitops#3284) and
  `docs/runbooks/in-cluster-service-discovery.md` cover internal calls. An
  in-cluster dependency is reached at
  `http://<svc>.<ns>.svc.cluster.local[:port]`, for example
  `mctl-api.mctl-api:8080`. The address comes from a gitops value, never from
  the public URL.

## Proposed solution

### Decision: `SHARED_SDK`, provisional and revised (2026-12-07)

Both independent reviewers returned "revise". The decision now means the
following.

- **The reusable unit is a contract.** It is a versioned `MCPServerDefinition`
  (v1alpha1) plus a validator and compiler that check it and link it to its
  inputs by digest. It is not yet a Go package that other services import.
- **S1a builds a local fixture runner over that contract.** It chooses neither
  the long-term runtime, nor the Go MCP SDK, nor the repository. It runs
  identical fixtures against mcp-go v1.7.0 and the official Go SDK v1.9.0, and
  measures the cost of a separately routed site handler for comparison.
- **The destination is #451's shared, multi-tenant, stateless runtime (option
  C), entered through MP2a.**
  - A per-endpoint deployment is the S1b vehicle for the product catalog.
  - Later they serve only dedicated, regulated or custom-code workloads.
  - S1b uses the same definition contract, so moving an endpoint to the
    MP2a runtime is a re-publish, not a rewrite.
- **Extraction needs a second consumer.** A shared Go package extracted from
  mctl-telegram or mctl-api is justified only when a second real Go consumer
  shows the duplication savings and compatible ownership.
- **The S1a fixture host repository is mctlhq/mctl-telegram** (task 3,
  2026-12-07), as a nested Go module with its own `go.mod`, so the service's
  production module and its pinned mcp-go v1.4.0 stay untouched. S1a's own
  implementation proposal lives there. **The Go MCP SDK is decided
  after S1a** (task 5), once both SDKs have run the same fixtures. The MP2a
  core's repository is a separate decision (task 5). Forgejo placement is
  conditional on mctl-agents#1169.

What would change this decision:

- To `BOUNDED_TARGET_RUNTIME`: MP2a acceptance, including the egress gate.
  The runtime is then the product, and the contract library is internal to it.
- To `REUSE_SITE_HANDLERS`: S1a shows that a separately routed handler for one
  site is cheaper and carries the same controls.
- To `DEFER`: evidence that the egress code or the SDK cannot be reused, or
  that an external product in the comparison table meets the invariants at
  lower cost and with acceptable placement of hosting and identity.

Counterarguments recorded:

1. A contract and compiler are a new ownership surface. Mitigation: keep them
   small and versioned. They live in a repository chosen by the owner, and no
   repository is created by this proposal.
2. Two static catalogs could each be served by a 50-line handler. True, but
   each copy would re-implement tool allowlisting, limits and redaction.
   Option A's duplication cost appears exactly when MP2b arrives. S1a measures
   this rather than assuming it.
3. The TypeScript and Python servers gain nothing. Accepted: this work makes no
   claim about them.
4. A shared runtime has a cross-tenant blast radius. Accepted as the main risk
   of #451's destination. MP2a and MP5 gates address it with isolation proofs
   before any external tenant (MP4).

### Stage sequence (binding; owner MP0 addendum and #451)

#451 MP1 corresponds to S1a plus S1b here. The earlier S2 corresponds to MP2b
and MP2c, S3 to MP3a, and S4 to the MP4/MP5 assessment.

| Stage | Scope | Entry gate | Exit evidence | Explicitly not in the stage |
| --- | --- | --- | --- | --- |
| S1a | Contract v1alpha1, validator, typed static resolver, local runner serving two disjoint fixture catalogs in one process | Task 1 review of this revision; owner GO; its own implementation proposal in mctl-telegram (nested module) | S1a-T1..T10 | Deployment, OAuth, OpenAPI, network, live content, new repository |
| S1b-1 | Product-catalog preview on the `mctl.ai` host (tenant `admins`, own path, not `/mcp`) | S1a accepted; SDK chosen (task 5); path chosen; live quota and TLS checked; #349 snapshot signed off by digest, because the preview route is publicly reachable; owner GO | Before the public route is attached, the served digest equals the signed-off one over the in-cluster Service URL; preview reachable; rollback by revert verified | Publication |
| S1b-2 | Product-catalog publication | S1b-1 accepted; owner GO | Live route serves the signed-off digest; legacy README link changed to `api.mctl.ai/mcp` (unarchive, one-line PR, archive) | n/a |
| MP2a | Shared stateless core for two synthetic tenants; Tenant Revision Store; route binding; tenant-keyed caches; quotas and concurrency; typed tenant audit; **controlled-egress gate** | Owner GO; core placement decided (task 5); #1169 only if Forgejo is chosen | MP2a-T1..T13, including both directions of the network-bypass proof and the ordered flag/policy sequence | External users, network target adapters in the production binary (a test-only adapter serves MP2a-T11) |
| MP2b | OpenAPI subset and explicit HTTP action adapters on one dispatcher | MP2a accepted, including the egress gate; external comparison (task 2); owner GO | MP2b-T1..T9 | Response projection beyond baseline bounds |
| MP2c | Deterministic response shaping | MP2b accepted | MP2c-T1..T3 | Arbitrary code, model calls |
| MP3a | Protected endpoints; scoped service credentials with a credential isolation mechanism | MP2a accepted (inbound authorization); MP2b accepted (credentialed network targets); grant-check mechanism and registry entries agreed with mctl-api | MP3a-T1..T9 | Per-user downstream OAuth |
| MP3b | Per-user delegated downstream OAuth | MP3a proven | MP3b outline | Shared grants |
| MP4 | Closed external pilot | MP2a, MP2b, MP2c and MP3a accepted; owner GO with tenant and cost cap | #451 MP4 criteria | Customer GitOps access |
| MP5 | Scale, hardening, measured TCO | MP4 evidence | #451 MP5 criteria | Rewrite of earlier stages |

The portfolio endpoint is not a stage here: mctlhq/portfolio#231 serves
`dmitriimashkov.com/mcp` as a Cloudflare Worker (task 3, 2026-12-07).

MP2a does not wait for S1b: it needs task 5 and its own GO. Whether S1b and
MP2a run in parallel is an owner decision at MP2a's GO.

MP6 (broader targets, distribution) and #236 aggregation stay on their own
gates. None of this is a first-revenue dependency.

### Architecture (target, MP2a onward)

```
 MCP client ──HTTPS──> Cloudflare (optional DNS/TLS/WAF; not the MCP Portal)
                        ──> Traefik ingress
                             │ route (host + path) -> canonical endpoint id,
                             │ set by the route; a client-supplied copy is stripped
                             ▼
 ┌──────────── shared stateless runtime (N replicas, platform-owned namespace) ──────────┐
 │ tracing + typed-error recovery wrap everything below                                  │
 │ endpoint id -> active revision (cache keyed by tenant/endpoint/revision)              │
 │   unknown, deleted, revoked or stale beyond bound -> refuse                           │
 │ request-size bound: min(endpoint bound, global cap), before parsing                   │
 │ MP3a: iss, aud == canonical resource, scope, principal/tenant/client, current grant   │
 │ input schema -> quota and concurrency (tenant, endpoint)                              │
 │ dispatcher: static resolver | OpenAPI / HTTP action adapter (MP2b, after egress gate) │
 │ output schema + response bound; projection (MP2c)                                     │
 │ typed outcome -> redacted tenant audit + OTel (allowlisted fields only)               │
 └──────┬──────────────────────────┬────────────────────────────┬──────────────────────────┘
        │ session connection       │ the only way out           │ credentialed targets (MP3a)
        ▼                          ▼                            ▼
  Tenant Revision Store      egress proxy: hostname allowlist   per-tenant worker or broker
  (PostgreSQL candidate)     per tenant/target; resolved-address  (own identity) -> Vault
                             checks
   NetworkPolicy (bootstrap chart): runtime pods default-deny ingress, except
   Traefik to the MCP port and named sources to the probe and metrics ports.
   Runtime pods default-deny egress, except
   DNS, egress proxy, revision store, authorization server Service, OTel collector
   (and the worker or broker from MP3a). No Vault for the shared runtime.
   networkTargetsEnabled (runtime values in gitops): gates every MP2b target.

 Control plane (MP4): validate -> compile -> publish (CAS) -> audit.
 Platform GitOps owns the runtime release, the namespace and its network policy.
```

S1a has no network path: an in-process runner, two fixture definitions, and a
test route table. S1b is one base-service release for the product catalog in
tenant `admins`, with the definition and snapshot in a ConfigMap. S1b makes no
outbound call. That is enforced only by the application having no outbound
code, and it is the reason S1b allows no network target.

### Tenant Revision Store (MP2a)

- **Store.** PostgreSQL is the candidate, provisioned through the existing
  database path. Platform GitOps owns the runtime release and network policy.
  The store owns tenant server, target and tool configuration. Tenant edits are
  not git commits and do not trigger Argo CD syncs.
- **Revisions.** A revision is immutable and content-addressed. Its id is the
  revision digest of the digest contract ("MCPServerDefinition"): SHA-256
  over the canonical bytes of the definition alone. The definition pins its
  snapshot by `spec.content.digest`, so the id covers the snapshot too; the
  snapshot's own content digest is verified separately at load.
  Database permissions refuse updates and deletes of revision rows. Snapshots
  hold credential references, never secret values.
- **Active pointer.** One row per (tenant, endpoint) holds the active digest
  and a version. Publish and rollback set the digest by compare-and-swap on
  the expected version, so a conflicting writer gets a conflict, not a lost
  update. Every publish, rollback and delete writes an audit row in the same
  transaction.
- **Runtime reads.**
  - On startup the runtime does a full load.
  - `LISTEN/NOTIFY` is only an invalidation hint, on a dedicated session
    connection, because transaction pooling drops `LISTEN`. The actual pooler
    mode must be verified (`NOT_RUN`).
  - After a reconnect, and every `R` seconds, the runtime fully reconciles.
  - An endpoint that has not reconciled successfully within the staleness
    bound `S` fails closed, as does an unknown, deleted or revoked one.
- **No extra broker by default.**
- **Bounds.** `R` and `S` are design parameters. The 200 ms publish-to-serve
  figure is a benchmark hypothesis, not an SLA.

### Controlled egress (MP2a gate, before any MP2b adapter)

Current state (evidence matrix, "Network enforcement point"):

- Tenant namespaces allow cluster and internet egress.
- NetworkPolicies are additive.
- A release cannot add a policy.
- The CNI matches policies by IP only.

The tenant rules isolate tenants. They are not a destination allowlist, so an
SSRF boundary for a runtime that calls tenant-chosen upstreams needs its own
enforcement. Design:

1. The runtime runs in a platform-owned namespace that renders no permissive
   tenant policy. A default-deny egress NetworkPolicy from the bootstrap chart
   allows only:
   - cluster DNS;
   - the egress proxy Service;
   - the revision store;
   - the authorization server's Service (MP3a);
   - the OTel collector;
   - from MP3a, the per-tenant workers or the credential broker.

   The shared runtime gets no route to Vault. Only the per-tenant workers or
   the broker reach Vault, under their own identities and policies.

   The MP3a per-tenant workers and the broker get the same default-deny
   policy and the same proxy path. Their one extra destination is Vault.

   The same bootstrap policy is default-deny for **ingress** too. Only the
   ingress controller reaches the MCP port. Probes and metrics use separate
   ports, open only to their named sources. The route-binding header is
   trusted only because no other workload can open a connection to the MCP
   port: a pod in a permissive tenant namespace could otherwise send a forged
   header straight to a runtime pod. If MP2a finds IP-only policy matching
   insufficient here, it adds an authenticated route assertion on the
   ingress-to-pod hop instead.
2. Upstream calls leave only through a forward egress proxy. **The proxy owns
   the IP-level checks.**
   - It enforces each tenant's own hostname allowlist, not the union of all
     tenants' lists. Tenants share the runtime's pods and identity, so the
     proxy cannot tell them apart by source address. MP2a chooses and proves
     one attribution mechanism:
     - an authenticated per-request tenant and target assertion, issued by the
       runtime's routing layer for the revision's target and verified by the
       proxy;
     - a proxy instance per tenant, each reachable only with that tenant's
       credential, plus a per-request endpoint and target assertion that the
       instance verifies;
     - another mechanism with equal isolation.

     A request with missing or mismatched attribution is refused.
     Attribution binds the tenant, the endpoint and the target. The proxy
     checks the requested host against the asserted target, not only against
     the tenant's list, so one target's assertion cannot reach another
     target's host.
   - It resolves the name, refuses the address classes in step 4, and connects
     to the address it checked. That pin is the DNS-rebinding defence.
   - It follows the agents egress-proxy placement. That Squid configuration
     still ends in `http_access allow all` at `9cefa57c`
     (`platform-gitops/infra-components/mctl-platform/mctl-agents-egress-proxy/proxy.yaml:47`),
     so it is a precedent for placement only, not for the allowlist or the
     attribution. A separate instance is likely, because the allowlist owner
     and the per-tenant attribution differ.
   - MP2a must show that the chosen proxy really does post-resolution refusal
     and address pinning. Squid's behaviour here is not verified (`NOT_RUN`).
     The alternative is a small proxy built on mctl-telegram's `netsafe`
     checks (resolve once, check, dial the checked literal). It is not a
     drop-in: `netsafe` skips refused answers and dials a public one
     (`mctl-telegram@e8dd948:internal/netsafe/netsafe.go:195-206`), while
     step 4 refuses the whole answer. A wrapper must refuse an answer that
     holds any refused address, before dialing.
3. Application checks stay as defence in depth, limited to what the
   application can see. Through a forward proxy (`CONNECT host:443`) its
   socket ends at the proxy, so it cannot verify the upstream's connected
   address. Passing an IP literal instead would break the proxy's hostname
   allowlist and TLS SNI. The guarded client therefore:
   - dials only the proxy;
   - checks each target URL against the revision: host, https, port 443, no
     IP literal;
   - refuses redirects (the discovery-hop exception in mctl-telegram's egress
     package does not apply);
   - enforces per-tenant time, size and concurrency bounds.

   Arguments never carry URLs, and specs are never fetched at runtime.
4. Refused address classes, enforced by the proxy after resolution:
   - loopback, unspecified and multicast;
   - RFC 1918;
   - link-local, including metadata addresses;
   - CGNAT `100.64.0.0/10`;
   - cluster pod and Service ranges, and node addresses;
   - IPv6 loopback, link-local and ULA;
   - IPv4-mapped and NAT64 forms of any of the above.

   An answer that mixes allowed and refused addresses is refused.
5. A runtime flag in gitops gates every network target, in a fixed order.
   - `networkTargetsEnabled` lives in the runtime's release values and
     defaults to `false`. While it is `false` the runtime refuses to load or
     call any MP2b target, whatever the tenant revisions in the store say.
     Each replica exports its effective value as a metric.
   - Tenant targets live in the revision store, outside git, so reverting the
     egress policy alone cannot disable them.
   - One commit does not order the two. The policy (bootstrap chart, root app)
     and the runtime release sync as independent Argo CD applications, and
     running replicas keep the old flag until their rollout completes. The
     order is therefore a sequence of separate changes, each gated on observed
     state:
     - **Enable:**
       1. Deploy the policy and the proxy.
       2. Run the bypass proof (step 6) on the live namespace and see it green.
       3. Only then, in a separate change, set the flag to `true`.
     - **Disable or roll back:**
       1. Set the flag to `false`.
       2. Confirm that every replica that can still serve or finish a call,
          terminating pods included, reports it disabled.
       3. Wait until in-flight network calls have drained; `callTimeout`
          bounds the wait.
       4. Only then, in a separate change, remove or relax the policy.
   - Candidate for MP2a, to be decided there: a startup self-check that dials
     a known refused address directly and keeps targets disabled if the dial
     succeeds.
6. The gate is proven in both directions (workspace detector rule). The
   proof runs from an ephemeral probe pod that carries the runtime's pod
   labels and ServiceAccount, so the same policies select it. Application
   checks in the runtime binary are never switched off for a test.
   - **Positive controls first.** Without the policy (in a test namespace),
     the probe reaches a synthetic target of each class: a pod IP, a Service
     IP, a node address, a metadata-address stand-in, an IPv6 target, Vault
     directly, and a public address that is not allowlisted. A class without
     a reachable control fails the proof; it is not skipped. If the cluster
     has no IPv6 route at all, that is recorded from the node's routing table
     as evidence, not assumed.
   - **With the policy,** each of those dials fails at the network layer, and
     only the proxy and the named dependencies are reachable.
   - An allowlisted target succeeds through the proxy.
   - **Mutation:** the policy is removed in a test namespace, and the same test
     must go red.

### MCPServerDefinition (v1alpha1, revised sample)

```yaml
apiVersion: mcpdecl.mctl.ai/v1alpha1   # versioned schema, not a CRD
kind: MCPServerDefinition
metadata:
  tenant: fixture-a                     # synthetic S1a tenant
  endpoint: catalog-a                   # stable id within the tenant
  # The revision id is the store-computed digest of the canonical bytes; it is not written here.
spec:
  endpoint:
    resource: https://catalog-a.example.test/mcp   # canonical resource; the audience when protected
    aliases: []                                # every alias is bound explicitly to this resource
  auth:
    mode: anonymous                     # anonymous | mctl-oauth (MP3a)
    # mctl-oauth:
    #   issuer: https://api.mctl.ai     # MCTL MCP authorization server (OAuthServer.BaseURL); not the ZITADEL issuer
    #   scope: mctl                     # the only scope issued; not a JWT claim, checked via MP3a's grant mechanism
    #   grant: current                  # current grant checked at call time; mechanism decided in MP3a
  content:
    snapshot: snapshot.json
    digest: sha256:<64 hex>             # must match at load; mismatch => refuse
    approvedBy: <owner principal>       # provenance, checked in review, not at runtime
    sourceRef: fixtures/catalog-a/snapshot.json   # reviewed with the definition
  limits:
    maxRequestBytes: 16384              # checked before JSON parsing
    maxConcurrentCalls: 4               # per endpoint; tenant quota applies on top (MP2a)
    callTimeout: 5s
    maxResponseBytes: 262144
    onOversize: refuse                  # the only allowed value before MP2c
    maxItemsPerPage: 50
  tools:
    - id: catalog_list_projects         # stable name; renaming is a new tool
      effect: read                      # read only; GET or annotations alone are not authorization
      description: List public projects with their evidence links.
      inputSchema:                      # documented JSON Schema subset
        type: object
        properties:
          cursor: { type: string, maxLength: 128 }
        additionalProperties: false
      outputSchema:
        type: object
        required: [items]
        properties:
          items:
            type: array
            maxItems: 50
            items:
              type: object
              required: [name, title]
              properties:
                name: { type: string, maxLength: 64 }
                title: { type: string, maxLength: 200 }
                links: { type: array, maxItems: 10, items: { type: string, maxLength: 512 } }
              additionalProperties: false
          nextCursor: { type: string, maxLength: 128 }
        additionalProperties: false
      source: { kind: static, collection: projects, op: list, fields: [name, title, links] }
    - id: catalog_get_project
      effect: read
      description: Get one public project by its name.
      inputSchema:
        type: object
        required: [name]
        properties: { name: { type: string, pattern: "^[a-z0-9-]{1,64}$" } }
        additionalProperties: false
      outputSchema:
        type: object
        required: [name, title]
        properties:
          name: { type: string, maxLength: 64 }
          title: { type: string, maxLength: 200 }
          summary: { type: string, maxLength: 2000 }
          links: { type: array, maxItems: 10, items: { type: string, maxLength: 512 } }
        additionalProperties: false
      source: { kind: static, collection: projects, op: getByKey, key: name, arg: name, fields: [name, title, summary, links] }
provenance:
  compiler: mcpdecl-compile@<sha>       # the tool that validated and lowered this revision
  compilerInputDigest: sha256:<64 hex>  # the definition without `provenance` (Digest contract); mismatch at load => refuse
  reviewedIn: <review reference>
```

The sample is a valid S1a fixture definition once each `<...>` placeholder
holds a real value. MP2b adds a `targets` list, which S1a refuses at load
(S1a-T4):

```yaml
spec:
  # MP2b only, after the MP2a egress gate:
  targets:
    - ref: synthetic-catalog-api
      baseURL: https://catalog.example.invalid     # fixed; https:443; no IP literal
      spec: { digest: "sha256:<64 hex>", openapi: "3.0.3", version: "1.2.0" }
      outboundAuth: { kind: none }                 # or { kind: vaultRef, ref: <tenant/endpoint/target-scoped path> } (MP3a); never the inbound token
  # An MP2b tool binds exactly one allowlisted operation:
  #   source: { kind: openapi, target: synthetic-catalog-api, operationId: listItems }
```

Selector semantics:

- Selectors are a closed set that is validated at load. There is no expression
  language.
- `kind: static` names a top-level array of the snapshot in `collection`.
- `op: list` returns the projected items, paginated with an opaque cursor.
- `op: getByKey` returns the one item whose `key` field equals the named
  argument, by exact string comparison. Otherwise it returns a typed
  `not_found`.
- `fields` is a projection allowlist. A field missing from an item stays
  missing; null is never invented.
- A selector that names a missing collection or field fails at load.

Rules:

- Tools are explicit. Each has an id, an effect, an `inputSchema` and an
  `outputSchema` from a documented JSON Schema subset, and a `source`.
- There is no dynamic target URL, no caller-supplied host, header or path, and
  no unreviewed code.
- The loader refuses an `effect` other than `read` until a separate
  effect-class decision.
- Per-tool authorization:
  - Anonymous endpoints have none.
  - On protected endpoints, a per-tool policy over principal and grant is
    endpoint-local.
  - Token scopes other than `mctl` need an mctl-api change (requirements.md,
    Open questions).
- One oversize rule per stage. Until MP2c, an oversize result is refused with
  `response_too_large` and nothing partial is sent. From MP2c it may be
  truncated with an explicit marker.
- Compiler linkage. The runtime loads a revision only if its content, spec and
  compiler-input digests verify.

Digest contract (decided in this revision; S1a-T4 tests it):

- Canonical bytes. A definition is YAML restricted to the JSON data model: no
  anchors, aliases, tags or merge keys, string keys only, no duplicate keys,
  and numbers within I-JSON (RFC 7493) limits. It is decoded to that model and
  serialized with RFC 8785 (JCS). A snapshot is JSON under the same rules.
  Input outside these rules is refused at load, not normalized.
- Revision digest, the trust anchor: SHA-256 over the canonical bytes of the
  whole definition, `provenance` included. Its expected value never comes
  from the artifact: in S1a it is a constant in the reviewed test table, and
  from MP2a it is the Tenant Revision Store's approval record.
- Content digest: SHA-256 over the canonical bytes of the snapshot. Its
  expected value is `spec.content.digest`, trusted because the revision
  digest covers it.
- Compiler-input digest: SHA-256 over the canonical bytes of the definition
  with the `provenance` member removed, so no digest covers itself. Its
  expected value is `provenance.compilerInputDigest`, trusted the same way.
  From MP2b each target's spec digest is part of the definition, and so of
  this input.
- A mismatch in any of the three refuses the revision. Key order and
  whitespace never change a digest.

### OpenAPI handling (MP2b): lower at review time, interpret nothing at runtime

| Approach | Verdict |
| --- | --- |
| Compile-time code generation into Go | Rejected. It needs a build per spec change and makes the image the policy. |
| Runtime interpretation of an arbitrary OpenAPI document | Rejected. The attack surface is the full spec grammar (`$ref`, polymorphism, serialization styles), and drift is silent. |
| **Reviewed lowering plus a bounded adapter** (recommended) | An offline compile step reads a pinned spec. For each allowlisted `operationId` it emits an explicit tool with input and output schemas, recorded in the revision with the compiler-input digest. At runtime the adapter only maps declared parameters to path and query, calls the fixed base URL through the egress path, and maps the JSON response to structured content. This is the serving-side mirror of mctl-telegram's catalog pin. |

Supported subset in MP2b. It is narrower than AWS AgentCore Gateway's in
methods, parameters, responses and auth, and it also refuses everything AWS
documents as unsupported (see "External comparison"):

- OpenAPI 3.0.x and 3.1.x documents, GET only.
- Every allowlisted operation has an `operationId`. Servers are https.
- Parameters: `in: path|query`, with `style: form|simple` and the default
  `explode`; primitive `string`, `integer` and `boolean`; `enum`.
- Responses: a single `200` `application/json` response. Every other status is
  a typed upstream error carrying only its status class.
- Local `#/components/schemas` `$ref`s, resolved at lowering time.

Refused at lowering, each with a named reason:

- remote `$ref`s;
- header, cookie or body parameters;
- the `deepObject` and `pipeDelimited` styles;
- `oneOf`, `anyOf` and `allOf` in any schema, parameters and responses alike;
- recursive `$ref`s, including a local schema that refers to itself;
- callbacks, webhooks and `links`;
- non-JSON media;
- security schemes other than none or a Vault-referenced static key.

HTTP actions, for APIs without OpenAPI, declare method, path, arguments and
result mapping explicitly. They run on the same dispatcher and egress path;
there is no second HTTP executor. They stay GET-only until a separate
effect-class decision.

Schema drift:

- The runtime never fetches the spec.
- A response that fails the declared output schema fails the call with a
  typed, redacted error.
- Re-lowering against a new spec digest produces a new revision.
- Drift that still matches the schema is not detectable offline. This is a
  stated limitation.

### Response shaping (MP2c)

MP2c adds:

- bounded field projection, rename and filter;
- array limits;
- pagination;
- explicit truncation (`truncated: true`).
  - `nextCursor` already exists from S1a for paginated tools.
  - MP2c adds only `truncated` (boolean). For every tool that allows
    truncation, the compiler adds it to the tool's `outputSchema`, and adds
    `nextCursor` where the tool does not have one yet, so `structuredContent`
    still validates.
  - Before MP2c, `truncated` does not exist and oversize is refused.
  - Truncation happens before the final `outputSchema` validation, so what is
    validated is what is sent.
  - Every cursor is bound to the revision digest and the normalized query; a
    cursor from another revision or query returns `invalid_input`.
  - How one cursor format resumes both a page and a truncated response,
    without gaps or duplicates, is an open question (requirements.md).
- `structuredContent` validated against `outputSchema`;
- safe normalization of errors.

Null, missing and error stay distinct. Baseline response bounds already apply
in S1a, MP2a and MP2b. MP2c enriches projection; it is not a security control.
It adds no arbitrary code and no model call.

### Identity and credentials (MP3a, MP3b)

- An anonymous public catalog needs no OAuth.
- **Authorization server.** It is the MCTL MCP authorization server in mctl-api,
  whose `issuer` is `OAuthServer.BaseURL`, `https://api.mctl.ai`
  (`oauth_handlers.go:77-79`). ZITADEL's OIDC issuer `https://auth.mctl.ai` is
  a different issuer. MCP endpoints do not accept it, and nothing here changes
  it.
- **Resource binding.**
  - The canonical resource comes from the trusted route binding.
  - Each endpoint publishes RFC 9728 metadata for that resource, naming the
    MCTL authorization server.
  - The resource is registered in mctl-api's registry (`OAUTH_MCP_RESOURCES`,
    `oauth_downstream.go`).
  - Issuance requires the exact RFC 8707 resource, and every call requires
    `aud` equal to it. There is no wildcard.
  - An alias works only if the revision store maps it to the same canonical
    resource.
  - A token minted for tenant A's endpoint is refused at tenant B's.
- **Checks on every call:**
  - from the token: signature against JWKS with a pinned `alg`, plus `iss`,
    `aud`, `exp`, `nbf` when present, and a principal;
  - from an authoritative source: the scope, tenant and client consistency,
    and the current status of the grant that issued the token.

  At the pin the access token cannot carry the second group:
  - its JWT payload has no `scope` claim
    (`mctl-api@6655fe2:internal/auth/oauth_server.go:2364-2401`);
  - `scope: mctl` appears only in the token response (`oauth_handlers.go:607`);
  - `/oauth/revoke` revokes refresh tokens only, so an access token stays
    valid until it expires (`oauth_handlers.go:618`);
  - no introspection endpoint exists;
  - there is no `nbf` claim either (same lines). The runtime checks `nbf`
    when present; MP3a decides with mctl-api whether it is minted.

  MP3a therefore agrees one of these with mctl-api:
  1. An internal grant-status check over the in-cluster Service URL. It is
     keyed by the grant that issued the token, and returns that grant's
     scope and status. It is cached for at most a stated bound, and an outage, a
     timeout or a malformed answer fails the call closed.
  2. A scope claim and a grant reference minted into the access token, plus a
     revocation path that reaches access tokens within a stated bound (for
     example a revocation list the runtime reads), with the same fail-closed
     rule.

  Both need a grant reference (an id or a generation) minted into the access
  token. Principal, client and audience alone cannot tell an old token from
  one issued after a revoke and a re-grant of the same tuple.

  A short token lifetime alone does not satisfy the current-grant
  requirement. It only bounds the delay of one of the mechanisms above.
- **Internal fetches.**
  - JWKS and any grant check go to mctl-api's in-cluster Service
    (`http://mctl-api.mctl-api.svc.cluster.local:8080`), read from
    `MCTL_API_INTERNAL_URL`.
  - The keys are cached for a bounded time. An unknown `kid` triggers one
    rate-limited refetch.
  - During an outage, cached keys are used until their bound and then the call
    fails closed.
  - The issuer string and the metadata URLs stay public identifiers, with
    allowlist entries (mctl-gitops#3284).
  - No public entrypoint is added for these paths, and origin mTLS is
    unchanged.
- **Client registration.** It happens only at the authorization server:
  CIMD-first (mctl-api#375), with DCR as the compatibility fallback. Whether
  DCR stays enabled for these resources is an explicit MP3a decision. CIMD
  identifies the client; it grants no authority.
- **No token passthrough.** The inbound token never reaches an upstream, a
  log or an error.
- **MP3a outbound credentials.**
  - Vault service-credential references are scoped to (tenant, endpoint,
    target).
  - **The shared runtime's identity reads no tenant credential.** All tenants
    share the runtime's pods and Kubernetes identity. An identity that can read
    several tenants' credential paths is a broad reader, and is not allowed.
  - MP3a chooses one isolation mechanism, with evidence:
    1. **Per-tenant credentialed workers.** A tenant's credentialed targets are
       dispatched to a worker with its own ServiceAccount and a Vault policy
       limited to that tenant's paths. The shared runtime keeps routing,
       validation and uncredentialed targets.
    2. **A credential-injecting broker on the egress path.** A separate
       component injects the credential. It binds the tenant, endpoint and
       target from
       an authenticated, per-request assertion issued by the runtime's routing
       layer, so the runtime itself never holds a secret. The broker's own
       read scope and confused-deputy behaviour are part of its acceptance: a
       request asserting tenant A must not obtain tenant B's credential.
       The broker originates the upstream HTTPS request itself: a `CONNECT`
       tunnel carries opaque TLS and cannot take an injected HTTP
       credential. Its own upstream traffic goes through the egress proxy
       like any other request; it has no direct egress.
  - Either mechanism verifies the tenant, the endpoint and the target of each
    request against the current revision. A request for a target that its
    endpoint does not name is refused, within one tenant too.
  - Until one mechanism is accepted, the shared runtime serves only targets
    with `outboundAuth: none`.
  - Rotation is picked up within a stated bound, without a redeploy.
  - Removing a credential makes calls fail closed.
- **MP3b: per-user delegated downstream OAuth.** It covers token custody,
  refresh and revocation, consent, and user/tenant/resource binding, with no
  shared grants. It is not a prerequisite for an MP4 pilot that uses service
  credentials.

### Redaction, telemetry and tenant audit

- **Typed outcomes.** Every result carries one outcome from a closed set:
  - `ok`, `invalid_input`, `not_found`;
  - `unauthorized`, `forbidden`, `quota_exceeded`;
  - `timeout`, `upstream_error` (with its status class), `egress_denied`;
  - `response_too_large`, `schema_violation`, `internal`.
- **Two channels, two rules.**
  - A **successful tool response** returns the tool's result. The result must
    be authorized, must validate against the tool's `outputSchema`, and must
    hold only the fields that schema declares. That is the only place where
    result data leaves the runtime.
  - **Every other sink** carries only allowlisted metadata. These sinks are
    error responses, logs, traces, metrics and audit. Logs include the MCP
    SDK's and the HTTP server's own parse and transport logs. Once they exist,
    the sinks also include ingress and proxy access logs, and worker or broker
    diagnostics. Each component applies the rule at its own boundary. The
    allowlist:
    - tenant, endpoint, revision, tool, correlation id;
    - outcome, duration, bounded size and count;
    - upstream status class, policy decision.
- **Never in any sink.** These appear in no sink, successful responses
  included:
  - tokens and credentials, and credential-bearing URLs;
  - inbound and upstream headers;
  - panic values;
  - upstream body fields that the output schema does not declare.

  Arguments and result data never appear in telemetry, audit or error
  responses.
- **Panic recovery.** It records `internal` with the tool and correlation id.
  The existing wrappers in mctl-api and mctl-telegram log the raw panic value
  (evidence matrix), so they are not copied. Changing those repositories is out
  of scope here.
- **Tenant audit (from MP2a).** Redacted metadata rows, readable only by the
  owning tenant (the MP4 console), with a retention bound. It reuses the OTel
  conventions (#411) and adds no new audit authority. It distinguishes
  timeout, egress refusal, upstream authentication, schema or projection
  failure, and unknown failure.
- **Secret sentinels.** Tests plant sentinels in the places that must not
  leak, and assert where each may and may not appear:
  - credentials, tokens, inbound and upstream headers, and panic values must
    appear in no sink;
  - upstream body fields outside the output schema must appear in no sink;
  - arguments and declared result fields must appear in no error response,
    log, span, metric or audit row.

  A declared result field in a successful response is expected data, not a
  leak.

  Schema validation cannot tell a credential from a permitted string, so the
  sentinels also run through the success path and the parsers:
  - a sentinel in a schema-valid result string reaches the client in
    `structuredContent` and in any mirrored text content, and nothing else;
  - a sentinel in a malformed request that the SDK or the HTTP server rejects
    reaches no log, span or metric;
  - from MP3a, an upstream fixture that echoes its injected credential into a
    declared field must not get that value to the client. The worker or broker
    refuses such a response; the exact rule is an MP3a decision, tested in
    MP3a-T9.

### Effort, cost and hosting (design estimates, `NOT_RUN`)

Assumptions:

- **Staffing.** One engineer-equivalent: implementation through DevLoop by an
  agent, with owner review. Figures are engineer-days of implementation and
  test. They exclude waits for review, approval and release.
- **Accuracy.** About ±50 %. These are the author's estimates for review, not
  measurements.
- **Workload.** S1: under 10 requests per minute per endpoint and a snapshot
  under 1 MiB. MP5: synthetic 10, 100 and 1000 endpoints are candidate
  benchmark scales, not an SLA.
- **Capacity.** The cluster was reported at 60-73 % memory, with no new nodes
  (`docs/plans/mcp-gateway.md`).

| Stage | Engineer-days | Main dependencies | Uncertainty | Cost model |
| --- | --- | --- | --- | --- |
| S1a | 4-7 | Task 1 (review of this revision); host repo decided (mctl-telegram, nested module) | Low to medium | None: local only |
| S1b | 2-4 for the product catalog | #349 content signed off; path; live `admins` quota; TLS | Low | Dedicated pod: (memory request ÷ node allocatable memory) × node monthly price, plus an ingress/TLS share. Requests 25m CPU / 48Mi; limits 200m / 128Mi. |
| MP2a | 25-40 | Core placement (#1169 if Forgejo); database provisioning; platform network-policy owner; proxy decision | High | Fixed: runtime replicas + database + proxy. Per endpoint: revision storage + cache memory. |
| MP2b | 10-15 | MP2a egress gate accepted; external table (task 2) | Medium | Plus upstream cost, borne by the tenant's target |
| MP2c | 5-8 | MP2b | Low to medium | None extra |
| MP3a | 15-25 | mctl-api grant-check mechanism; registry (#1062); Vault policy layout; credential isolation mechanism (per-tenant workers or broker) | Medium to high | Vault and ExternalSecret objects per target; per-tenant workers or a broker |
| MP3b | 15-25 | MP3a proven; custody and consent design | High | Token storage |
| MP4 | 30-50 | MP2a-c and MP3a; custom-domain choice (Cloudflare for SaaS Custom Hostnames vs a wildcard platform domain); owner GO with a tenant and cost cap | High | Plus custom-hostname fees if Cloudflare for SaaS is chosen (pricing not read) |
| MP5 | 20-40 | MP4 evidence | High | Measured by MP5 itself |

No prices are filled in. Node prices and allocatable memory were not read
(`NOT_RUN`). The earlier "< 1 USD per endpoint" figure is withdrawn as
unmeasured.

Hosting modes:

- **Managed, operator-provisioned.** S1b releases now. Later, operator publish
  to the MP2a runtime. It needs runbooks for domain, TLS, rollback, deletion
  and support.
- **External self-service (MP4).** It needs:
  - tenant-authored definitions with validation;
  - verified domain ownership and takeover safety;
  - quotas and metering;
  - abuse handling;
  - deletion;
  - support.

  It is not justified before MP2a and MP3a pass.

S1b rollout and rollback:

- Each endpoint is one base-service release, and the image is pinned by
  digest.
- A definition change is a ConfigMap change, which rolls the pod.
- Rollback is a git revert, which Argo CD syncs.
- Removal deletes the release. The site's `/` route is untouched.

### Exact minimal next slice: S1a (separate owner GO, its own implementation proposal)

S1a is local fixtures only:

- The v1alpha1 schema with a loader and validator. Decoding is closed:
  unknown and duplicate keys are refused. The validator checks digests, the
  tool allowlist, `effect: read`, the JSON Schema subset for input and output,
  and the selector closure. Digests follow the digest contract above
  (RFC 8785 canonical bytes; the expected revision digest never comes from
  the artifact itself).
- The typed static resolver.
- A runner that serves two disjoint fixture definitions in one process. A test
  route table binds them; the `Host` header never selects.
- Pipeline order:
  1. Tracing, the outermost layer.
  2. Typed-error recovery.
  3. Endpoint binding from the request line and headers only. An unbound
     route is answered 404 before any body is read, so its body size never
     matters.
  4. Body read for a bound endpoint, capped at the smaller of the endpoint's
     `maxRequestBytes` and a fixed global listener cap. Over the cap: 413,
     before JSON parsing.
  5. Tool allowlist.
  6. Input validation.
  7. Concurrency.
  8. Resolver.
  9. Output validation and the response bound.

  Every rejection and panic is therefore traced and typed.
- The same fixtures, against one pinned MCP protocol version, run on mcp-go
  v1.7.0 and on the official Go SDK v1.9.0. Task 5 chooses the SDK from that
  comparison.
- One or two tools per catalog.
- No deployment, OAuth, OpenAPI, network or live content, and no new
  repository.

## Alternatives

- **A. Site-specific handlers with shared content contracts.** Embedding a
  server in the static nginx images is not viable. A separately routed handler
  per site is viable, and S1a measures its cost for comparison. Each copy
  would carry its own allowlisting, limits and redaction.
- **C. Pooled multi-tenant runtime.** This is no longer dropped. It is #451's
  destination, entered through MP2a with isolation proofs before any external
  tenant. The cross-tenant blast radius is addressed by the MP2a and MP5 gates,
  not avoided by staying per-endpoint.
- **D. Extend the #236 aggregation gateway.** Dropped. D6 defers it, and this
  work adds no aggregation.
- **Adopt an external OpenAPI-to-MCP product.** None is adopted, and none is
  rejected on runtime evidence; see "External comparison".
  - The managed gateways (AWS, Azure) are hosted by their vendors. Azure
    also offers a self-hosted gateway, but only in its Developer
    (non-production) and Premium tiers. Both validate JWTs from external
    identity providers, so identity need not move, but tool and policy
    configuration would be managed in the vendor's service.
  - FastMCP is a Python library. Its defaults expose every operation and
    forward incoming client headers other than `Authorization`, `Cookie`,
    connection and MCP transport headers. It would need route exclusions and
    `forward_client_headers=False` to meet the allowlist and no-passthrough
    invariants.
  - Context Forge is a self-hosted gateway with its own identity plane, and
    would be a new service.

## External comparison (documentation only, `NOT_RUN`)

Re-read for task 2 on 2026-12-07 from primary documentation and release
metadata (https://github.com/mctlhq/.github/issues/450#issuecomment-7484140512). No product was run, called or trialled. Schema parity and
runtime behaviour are unobservable without running the products. No newer
release of the four open-source pins existed on 2026-12-07; FastMCP's v3.4.13
of the same day is its maintenance line.

| Product | Release and licence | OpenAPI subset | Inbound auth | Outbound credentials | Deployment | Sources |
| --- | --- | --- | --- | --- | --- | --- |
| AWS AgentCore Gateway | Managed service, rolling documentation | 3.0 and 3.1. `operationId` required on exposed operations; a valid server URL, https not required. `application/json` is the only fully supported media type (the feature table also lists XML and form media). Composition (`oneOf`/`anyOf`/`allOf`), parameter serializers, callbacks, webhooks and links unsupported. All standard HTTP methods. | JWT, IAM identity, authenticate-only, or no authorization | For OpenAPI targets: none, gateway service role (SigV4), API key, OAuth (client credentials, authorization code, token exchange), JWT-SVID (preview). No caller IAM credentials and no token passthrough. | AWS managed | https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-schema-openapi.html ; https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-inbound-auth.html ; https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-outbound-auth.html |
| FastMCP | v4.2.7 (2026-12-04), Apache-2.0 | 3.0 and 3.1 through `from_openapi`. Every endpoint becomes a tool by default (`openapi.mdx:103`); `RouteMap` exclusions narrow it. Full keyword parity unobservable. | Configurable | HTTP client headers and hooks. Over HTTP, incoming client headers are forwarded except `Authorization`, `Cookie`, connection and MCP transport headers, so a custom credential such as `X-Api-Key` reaches the API (`:441`). `forward_client_headers=False` or a list of names narrows it (`:443`). | Python library or server, self-hosted | https://github.com/PrefectHQ/fastmcp/blob/v4.2.7/docs/integrations/openapi.mdx |
| IBM MCP Context Forge | v1.1.2 (2026-11-25), Apache-2.0 | Generates MCP tool schemas from OpenAPI (`POST /v1/tools/generate-schemas-from-openapi`, since v1.0.5). The full import subset is unobservable. | Bearer JWT; the README also lists Basic and custom schemes | Per-tool REST credentials, including SigV4 | Self-hosted gateway | https://github.com/IBM/mcp-context-forge/releases/tag/v1.1.2 ; https://github.com/IBM/mcp-context-forge/releases/tag/v1.0.5 |
| Azure API Management MCP | Managed service | Exports selected REST operations as tools, with no resources or prompts. OpenAPI 3.1 is import-only, and recursive definitions are unsupported. | JWT validation (Microsoft Entra ID or other identity providers), key-based or OAuth | APIM policies, managed identity, keys | Azure managed; MCP servers in the classic Developer, Basic, Standard and Premium tiers and the v2 tiers. The MCP overview also names the self-hosted gateway, which exists only in the classic Developer (non-production, one node) and Premium tiers. | https://learn.microsoft.com/en-us/azure/api-management/mcp-server-overview ; https://learn.microsoft.com/en-us/azure/api-management/export-rest-mcp-server ; https://learn.microsoft.com/en-us/azure/api-management/api-management-api-import-restrictions ; https://learn.microsoft.com/en-us/azure/api-management/api-management-features |
| mark3labs/mcp-go | v1.7.0 (2026-11-30), MIT | n/a | n/a | n/a | Go library. The fleet pins v1.0.0 (mctl-api) and v1.4.0 (mctl-telegram). | https://github.com/mark3labs/mcp-go/releases/tag/v1.7.0 |
| modelcontextprotocol/go-sdk | v1.9.0 (2026-11-30). Its `LICENSE` describes a move from MIT to Apache-2.0: new code, specification and consented contributions are Apache-2.0, unconsented earlier contributions stay MIT, and non-specification documentation is CC-BY-4.0 (GitHub reports `NOASSERTION`). | n/a | n/a | n/a | Official Go library | https://github.com/modelcontextprotocol/go-sdk/releases/tag/v1.9.0 ; https://github.com/modelcontextprotocol/go-sdk/blob/v1.9.0/LICENSE |

## Platform impact

- **Migrations.** None in this proposal. S1b adds releases and changes no
  existing service; the site releases keep path `/`. MP2a adds:
  - a platform-owned namespace with its own NetworkPolicy;
  - a database;
  - an egress proxy, or a share of the existing one.

  It adds no nodes.
- **Backward compatibility.**
  - `api.mctl.ai/mcp`, the Cloudflare Portal at `mcp.mctl.ai` and the line I
    downstream doors are unchanged.
  - What `mctl.ai/mcp` returns live is `not observed` (mctl-web has no page
    there at the pin), but a legacy README points there. The product
    catalog does not use that path, and the README link changes to
    `api.mctl.ai/mcp` in S1b-2 (task 3).
- **Resource impact.**
  - S1b: about 48Mi of requests for the product-catalog release in `admins`,
    whose Service quota was 9/10 on 2026-12-01; live usage is checked before
    S1b.
  - MP2a: fixed runtime, database and proxy footprint, sized in MP2a
    (`NOT_RUN`).
- **Risks and mitigations.**
  - **SSRF.** S1 has no egress. MP2b is blocked until the network-layer gate
    is proven in both directions. Application checks are defence in depth.
  - **Cross-tenant exposure.**
    - Endpoints are selected only by trusted route binding.
    - Caches and audit are keyed by tenant.
    - Tokens are bound to the audience and the current grant.
    - The MP2a tests use two synthetic tenants with colliding names.
  - **Content leak.**
    - The snapshot is pinned by digest and approved by its owner.
    - There are no private GitHub reads at runtime.
    - Snapshots are reviewed before publish.
  - **Stale or lost configuration.** CAS on the active pointer, authoritative
    reconciliation, and fail-closed beyond the staleness bound.
  - **Secret leakage through logs.** Typed errors, allowlisted metadata in
    every sink other than a successful result, and sentinel tests. Panic
    values are never recorded.
  - **Cross-tenant credential reads.** The shared runtime's identity reads no
    tenant credential. Per-tenant workers or a broker hold them (MP3a).
  - **Divergent copies.** No code is extracted until a second Go consumer
    justifies it.
  - **TLS secret sharing between two ingresses.** Not verified; the S1b
    preview acceptance checks it (`NOT_RUN`).
  - **Abuse of public endpoints.** Cloudflare WAF and rate limiting are
    optional. The server enforces request and response caps, concurrency
    limits, pagination, no fan-out and zero model calls.

## Revision history

- **2026-12-01.** Investigator run: evidence matrix, options, sample
  definition, acceptance plan, estimates, and decision `SHARED_SDK`.
- **2026-12-02 (mctl-gitops#3149).** Appended an amendment for independent
  review that reconciled the proposal with the MP0 addendum and #451.
- **2026-12-07 (this revision).** Folds that amendment and the 2026-12-06
  independent review into the body. The appended amendment section is
  removed. The changes:
  - stage order MP1 -> MP2a -> MP2b -> MP2c -> MP3a -> MP3b -> MP4 -> MP5;
  - the egress gate at the network layer;
  - trusted route binding, current-grant checks and issuer naming;
  - typed selectors, output schemas, limits and one oversize rule;
  - typed redaction;
  - per-stage estimates and a cost model;
  - the external table;
  - exact evidence lines, with deltas to current main;
  - the corrections recorded in the evidence matrix.

  Original `NOT_RUN` and `not observed` tags are kept.
- **2026-12-07, second amendment.** Answers the task 1 review of
  `5f38d153` / digest `25e8b721`
  (https://github.com/mctlhq/.github/issues/450#issuecomment-7467637932,
  CHANGES_REQUESTED):
  - the S1a host repository moves to task 3, and the SDK stays in task 5;
  - closed decoding, canonical digests and sharper S1a oracles;
  - redaction sinks extended to parsers, access logs and the success path;
  - default-deny ingress for the runtime;
  - tenant attribution at the egress proxy;
  - scope and revocation checks moved to an authoritative source, because
    the access token carries neither;
  - bypass proofs from a probe pod, with positive controls;
  - task dependencies for S1b and MP3a;
  - corrected evidence pins.
- **2026-12-07, third amendment.** Folds in the owner's task 3 decisions
  (https://github.com/mctlhq/.github/issues/450#issuecomment-7468280168): portfolio#231 serves the
  portfolio endpoint and S1b keeps only the product catalog; S1a in
  mctl-telegram as a nested module; a product-catalog path other than
  `mctl.ai/mcp`, with the legacy link moved to `api.mctl.ai/mcp`; tenant
  `admins`; #349 content signed off at the S1b GO.
- **2026-12-07, fourth amendment.** Answers the repeat task 1 review of
  `3ee4cf4b` / digest `999423e9`
  (https://github.com/mctlhq/.github/issues/450#issuecomment-7473976424,
  CHANGES_REQUESTED, narrow). By owner decision, a narrow re-check of these
  findings closes task 1, with no further full round:
  - S1a: a decided digest contract (RFC 8785, three digests, one external
    trust anchor), a valid synthetic sample without `targets`, the exact
    bytes `maxResponseBytes` counts, process-level outbound observation with
    a positive control, and a non-projected-field sentinel;
  - S1b: the preview serves the signed digest before the public route; the
    README link moves at publication; the stage table mirrors the task
    dependencies;
  - MP2a entry criteria: a test adapter as the flag's positive control,
    terminating replicas in the disable check, target attribution within a
    tenant, and whole-answer refusal around `netsafe`;
  - MP3a entry criteria: authority bound to the issuing grant, `nbf` when
    present, endpoint and target checks in workers and brokers, and broker
    HTTPS origination;
  - the Tenant Revision Store's revision id is the contract's revision
    digest (definition alone; the snapshot is pinned inside it);
  - evidence pins: the Connect JWT change, the moved discovery caller, the
    descriptor test, the portfolio image digest and the `docs/` path root;
  - "DevLoop stays open" means the proposal is not closed and its status
    stays `needs-triage`; the DevLoop workflow run itself has finished.
- **2026-12-07, fifth amendment.** Fixes the three regressions of the
  fourth that the narrow re-check of `d8f7a9b9` / digest `53913858` found
  (https://github.com/mctlhq/.github/issues/450#issuecomment-7474937060): the MP3a broker has no direct egress; the proxy-per-tenant option
  binds endpoint and target; S1a-T4 tests each digest of the contract, and
  S1b sets the expected revision digest in gitops values. The two S1a
  partials became task 4 DoD items. Task 1 is closed as `PASS_WITH_NOTES` by
  owner decision.
- **2026-12-07, sixth amendment.** Task 2, the external comparison
  (https://github.com/mctlhq/.github/issues/450#issuecomment-7484140512): the table is re-read from primary sources and corrected (AWS
  server URLs, inbound and outbound auth; FastMCP header forwarding; Context
  Forge OpenAPI schema generation; the Azure self-hosted gateway and
  identity providers; the go-sdk licence text). The "Alternatives" text
  follows it. By owner decision, MP2b also refuses composition in any
  schema, recursive `$ref`s and `links`, so its subset covers every AWS
  refusal.
