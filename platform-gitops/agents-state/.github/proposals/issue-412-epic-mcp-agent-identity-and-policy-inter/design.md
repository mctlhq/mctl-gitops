# Design: issue-412-epic-mcp-agent-identity-and-policy-inter

## Current state

The `.github` repository holds the roadmap, plans and spike evidence. It holds no production OAuth code. The relevant pieces are:

- `docs/plans/mcp-gateway.md`.
  - The "Revision 2026-11-15: gateway deferred, identity first" section and decision **D6**: the mctl-owned gateway (G1-G5) is deferred. "Line I: two doors" is the chosen model.
    - Each MCP server keeps its own authorization server (the "own door").
    - Each server also accepts an mctl-api access token with `aud` = its resource, verified offline through mctl-api's JWKS, with `sub` = `prn_...`.
  - The section notes: "Without a gateway there is no token exchange". RFC 8693 existed only for the gateway acting as the user.
  - Decision D2 states that mctl-api is the authorization server and ZITADEL is the IdP behind it.
  - The "Authorization servers today (probed 2026-11-15)" table lists own authorization servers for tg, seerrsense, coolify and alice, and Cloudflare Access for projects.
- `roadmap/epics/mcp-gateway.yaml` (lifecycle `paused`, root .github#236):
  - `g0a-token-hardening` = mctl-api#805 (required).
  - `i0-resource-registry` = mctl-api#1062 (required). Its slice 1, mctl-api#1064, shipped in 4.161.0 with an empty registry.
  - I1-I5 and G1-G5 are `required: false`.
- `docs/spikes/mcp-gateway-g0.md` lists the production OAuth hooks, as [CODE] pinned at `mctl-api@98bbf8c`:
  - `internal/api/oauth_handlers.go:handleOAuthToken` accepts only `authorization_code` and `refresh_token`. Anything else returns `unsupported_grant_type`, and `resource` was ignored at that SHA.
  - `internal/auth/oauth_server.go:jwtPayload` held `iss,sub,pid,groups,iat,exp`, with no `aud`.
  - `handleOAuthMeta` and `handleProtectedResourceMeta` are in `internal/api/router.go`.
  - Canonical per-tool, action-time authorization lives in `internal/auth/principal_authz.go:PrincipalAuthz.Apply` and `internal/api/tenant_authz_principal.go:authorizeSubject` (503 when it cannot decide).
  - `internal/mcp/owner_tools.go:ownerOnlyCallMiddleware` is the precedent for keeping "decided no" separate from "could not verify".
  - These are historical facts at that SHA. The current state is under "Re-verified on 2026-12-12".
- `docs/spikes/mcp-gateway-g0/` is the precedent for a stdlib-only, offline Go reference model:
  - `go.mod` declares module `mctl.ai/spikes/mcpgatewayg0`, go 1.22.
  - `model/token.go` holds an Ed25519 JWT with a JWKS and a `FakeClock`. `model/exchange.go` holds an RFC 8693-shaped exchanger, and `model/policy.go` the effective-policy cache.
  - `fixtures/keys.json` holds fixture-only seeds.
  - The model runs in CI through `.github/workflows/workflow-tests.yml`, which sets up Go from that `go.mod` and is path-filtered per spike directory.
- `docs/spikes/enterprise-identity.md` (#374, revision 2) applies to this work in four ways:
  - It sets the revocation worksheet: every enabled path needs an owner and a bound, and UNSET counts as UNKNOWN.
  - It sets explicit path states: ENABLED, EXCLUDED_BY_SCOPE or UNKNOWN.
  - It sets a policy floor: zero cross-tenant mutation, zero fallback to email/group/default-tenant authority, zero privilege resurrection.
  - Its federation verdict is DEFER.
- `docs/spikes/agent-client-compatibility.md` and its `agents.json` (#290) provide a doc-sourced host matrix with `[DOC]` and `unknown` evidence tags. The Copilot CLI row notes `client_credentials` support, sourced from documentation only. Its verdict is pending a live run.
- `roadmap/epics/unified-identity.yaml` (completed) covers canonical human, agent and service principals, MCP OAuth with CIMD, and delegated identity. Those are the principal types this spike must keep distinct.
- `roadmap/schemas/spike-definition.schema.json` and `.github/ISSUE_TEMPLATE/spike.yml` govern any later spike manifest or issue. Manifest publication for #412 is a separate follow-up, per the issue.
- AGENTS.md lists each spike report under "Spikes".

### Re-verified on 2026-12-12

Code at `mctl-api@106b123c`, deployment at `mctl-gitops@f3d305abb`. These are [CODE] and [CONFIG] reads, not [LIVE]. The inventory task re-pins them.

- [CONFIG] mctl-api is declared in `bootstrap/templates/mctl-platform/mctl-api.yaml`: `replicaCount: 2`, image `4.186.3`, `OAUTH_JWT_SIGNING_ALG: EdDSA`, `OAUTH_JWT_REQUIRE_AUD: "true"`, `OAUTH_JWT_ACCEPT_HS256: "false"`. No `OAUTH_TOKEN_TTL` or `OAUTH_MCP_RESOURCES` entry appears in the template env; `envFrom` secrets were not read, so both are UNKNOWN there.
- [CODE] `internal/api/oauth_handlers.go` accepts only `authorization_code` and `refresh_token`. The access token TTL defaults to 1 h with a 24 h ceiling (`cmd/api/main.go`).
- [CODE] `private_key_jwt` client authentication exists for CIMD clients (`internal/auth/cimd/assertion.go`): maximum assertion lifetime 5 min, clock skew 1 min, exactly one audience.
- [CODE] A one-time `jti` record already works across replicas: `internal/auth/oauth_cimd.go:consumeJTI` calls `flowstore.PutOnce` (one `INSERT ... ON CONFLICT` on Postgres) and fails closed. Without a flow store it falls back to process memory, which an ID-JAG adapter must not accept. Its retention is `exp + skew - now`, with no term for divergence between replica clocks.
- [CODE] Principal status is cached for 5 min (`internal/principals/resolver.go:CacheTTL`). `Forget` clears only the replica that handled the disable, so with 2 replicas the other can keep answering "active" for up to that TTL.
- [CODE] Disabling a principal or revoking its sessions ends refresh, not access tokens already issued (`internal/auth/oauth_server.go:RevokePrincipalSessions`).
- [CODE] `external_identities` is unique on (`provider`, `issuer`, `subject`). It has no IdP tenant column, which a multi-tenant issuer needs (ID-JAG draft-04 section 3.1).
- [DOC] Line I is paused (.github#236, 2026-11-15). The domain servers' mctl doors (I1-I5) are planned there, not delivered, so a Role A pilot cannot assume any domain MCP server accepts an mctl token. Each repository's state is UNKNOWN until the inventory checks it.
- Not observed: live runtime configuration, `envFrom` secret contents, ZITADEL version and token-exchange capability.

## Proposed solution

The deliverable is a decision spike inside `.github`, following the G0 pattern. It changes no production component.

### 1. Report: `docs/spikes/mcp-agent-identity.md`

Sections:

1. **Non-claims and evidence tags.** The tags are [CODE], [CONFIG], [DOC], [REF] and [LIVE], plus UNKNOWN. The section restates the governance limits: planning only, D6 preserved, no account linking.
2. **Inventory (line I and #236).** Pin mctl-api to a current SHA and verify each of the following against the G0 hook list above:
   - grant types in `handleOAuthToken`;
   - RFC 8707 `resource` binding and the `OAUTH_MCP_RESOURCES` registry (mctl-api#1062/#1064);
   - JWKS/`kid` rotation and `aud` enforcement (mctl-api#805);
   - service principals and grants;
   - session and refresh revocation;
   - audit records;
   - protected-resource metadata.

   Also inventory ZITADEL's issuer/JWKS, its token-exchange support and its trust registration. Each row carries an evidence tag and SHA or path. Each row also gets a path state (ENABLED, EXCLUDED_BY_SCOPE or UNKNOWN), reusing the #374 worksheet columns: owner, residual access, enforcement point.
3. **Specification pin table.** One row each for EMA (ext-auth `specification/stable/enterprise-managed-authorization/2026-07-28`, SEP-990), SEP-1046 (client credentials) and MCP interceptors. Each row gives the source URL, commit or revision, retrieval date, maturity, required server and client behaviour, and the dependent RFCs (6749 §4.4, 7523, 8693, 8707, 9728).
4. **Compatibility matrix.** Rows are hosts and SDKs: Claude, the Agent SDK, the MCP TypeScript, Python and Go SDKs, ZITADEL, and the agents in `agent-client-compatibility/agents.json`. Columns are capabilities: EMA client role, EMA AS role, client credentials, interceptors, and authorization-code fallback. Every cell is one of `documented`, `fixture-tested`, `live-proven` or `unknown`. Cells start from `agents.json` where it applies. No cell is upgraded without its evidence.
5. **Role design.** The roles are kept distinct: user delegation, client credentials, SSO and service identity.
   - **EMA Role A (MCTL as RS/AS).**
     - The extension point is a new `urn:ietf:params:oauth:grant-type:jwt-bearer` branch in `handleOAuthToken`. Authorization server metadata advertises `urn:ietf:params:oauth:grant-profile:id-jag` only while the branch is enabled.
     - **Trust entry**, the one allowed set: enterprise issuer; expected IdP `tenant` claim or its required absence; JWKS URI and one asymmetric algorithm; MCTL tenant; one client id; allowed resources; allowed scopes; maximum assertion lifetime. (issuer, IdP tenant, client id) is unique, so a request selects one MCTL tenant and cannot choose another. Subjects come from explicit links only: (issuer, IdP tenant, `sub`) to `prn_`. There is no just-in-time linking.
     - **Check order**, each with its own reason code: client authentication; `typ`; issuer; entry for (issuer, IdP tenant, authenticated client); signature and key; `aud`; `client_id` equals the authenticated client; time claims and lifetime; `jti` present; `resource`; subject link; principal status and membership; scope; atomic `jti` consume; mint. Only the last two change state. `resource` and `scope` are optional in EMA; requiring them is a deliberate fail-closed choice.
     - **Replay**: single use, in the shared store, reusing the mechanism of `flowstore.PutOnce` under a new kind. Retention is `exp + skew - now + D`. Model defaults follow mctl-api (lifetime 5 min, skew 1 min) with `D = 2 x skew`; a real IdP may issue longer lifetimes, which the matrix records.
     - **Keys**: cached per JWKS URI with a maximum age and a bounded refetch rate. Removing a key takes effect within the maximum age; removing the trust entry takes effect on the next request, because entries are read per request.
     - **Token**: a normal mctl-api access token. `aud` is one registered resource, `exp <= idjag.exp`, no refresh token. Downstream authorization stays per tool at call time.
     - **Offboarding bounds**, which the report fills per path:

       | Event | New ID-JAG | Token already issued |
       | --- | --- | --- |
       | Principal disabled in MCTL | Refused at once (uncached read) | Refused after at most the status cache TTL where status is checked; until `exp` at an offline verifier |
       | Tenant membership removed | Refused once the membership source shows it (its delay is UNKNOWN) | Refused at call time where membership is checked; until `exp` offline |
       | Identity link revoked | Refused at once | Until `exp`, unless the principal is also disabled |
       | Removed at the IdP only | IdP should issue none (UNKNOWN per IdP); an unused ID-JAG works until `exp + skew` | Until `exp`, which is not after the ID-JAG's |
       | Trust entry or client removed | Refused at once | Until `exp` |
       | IdP signing key removed | Refused within the maximum key-set age | Until `exp` |

   - **EMA Role B (Workspace/PA as client).**
     - The client performs RFC 8693 at the enterprise IdP, gets an ID-JAG, and redeems it through RFC 7523 at the upstream AS. It verifies that the upstream resource metadata (RFC 9728) names that AS and that the AS metadata issuer matches.
     - **Upstream credential key**: (principal, MCTL tenant, client id at the upstream, upstream AS issuer, resource). One user in two tenants, two clients, two servers or two resources holds separate records. The IdP subject-token credential has its own key: (principal, MCTL tenant, IdP issuer, IdP client id). ID-JAGs are never stored.
     - **Lifetime**: usable until `min(exp, received + max_cache_age) - skew`. No expiry means no caching. No refresh token is kept for the EMA grant: a new token needs a new ID-JAG, so IdP offboarding takes effect within one access token lifetime or the cache age.
     - **Delegated OAuth credentials** (fallback) may carry refresh tokens. They use the same key and the same checks, and are never refreshed for an offboarded principal.
     - **Revocation**: the state check before every use is the gate; deleting records is cleanup. Each connection carries a revocation epoch in the shared store, and a write succeeds only if the epoch is unchanged since the redemption started. Upstream revocation (RFC 7009) is best effort and its failure is recorded as unknown.
     - Nothing is passed through, and no shared enterprise credential exists. PA can reuse the client contract but holds no Workspace grants.
     - **Fallback** to delegated OAuth needs a successful metadata read that lacks the ID-JAG profile, plus tenant policy allowing it. Everything else fails closed.
   - **Client credentials (SEP-1046).**
     - The client authenticates with `private_key_jwt` (RFC 7523 client authentication), never a shared secret.
     - The token's subject is a service principal from `unified-identity`, bound to one tenant and one resource.
     - The service principal never stands in for a human.
     - Revocation is tied to the service credential's own rotation scope. User disable does not revoke a service credential (see the #374 worksheet).
   - **Interceptors.** A research-only adapter sits in front of canonical authorization. Its decision is combined as `final = canonical AND interceptor`. It can only narrow. An interceptor error or timeout, or a missing interceptor, leaves the canonical decision unchanged. Unknown tools stay deny-by-default. Metadata is never authority.
6. **Verdicts.** One per unit, with the owner gate each still needs. The expected defaults, which the evidence can change:
   - Role A: BOUNDED_PILOT or DEFER, depending on whether a trusted IdP fixture exists.
   - Role B: DEFER until #416 sets demand.
   - Client credentials: DEFER, or ADOPT_THIN_ADAPTER only if a concrete machine consumer is named.
   - Interceptors: DEFER, because they are experimental.
7. **Follow-up work items.** Each is scoped to one repository (mctl-api, mctl-agents or a domain MCP server), lists its dependencies, and carries "requires separate owner authorization". None is filed with `agents:intake`.

### 2. Reference model: `docs/spikes/mcp-agent-identity/`

The model is a new, self-contained Go module, `mctl.ai/spikes/mcpagentidentity`, go 1.22, with no `go.sum`. It reuses the G0 approach (Ed25519 JWT, JWKS, `FakeClock`) by copying the small helpers. It does not import G0, so G0's evidence stays frozen.

Layout:
- `model/idjag.go`: trust entries, ID-JAG claims and the verifier with its check order and reason codes.
- `model/keys.go`: the key-set cache with maximum age, bounded refetch and failed-fetch handling.
- `model/replay.go`: the put-once store interface, a shared in-memory implementation used by two verifier instances, and a failing implementation.
- `model/authserver.go`: the jwt-bearer and client-credentials grants, the authorization-code baseline stub, scope intersection, and `unsupported_grant_type`.
- `model/principal.go`: principals (human, service), explicit links, tenant memberships, revocation and grants.
- `model/downstream.go`: per-tool, action-time authorization that re-reads current grants and ignores `_meta`, headers and client-asserted tenant.
- `model/interceptor.go`: the narrowing-only adapter, with fail-to-canonical behaviour on error or timeout.
- `model/client.go`: the Role B client. It runs the token exchange against a fake IdP and redeems at a fake upstream AS.
- `model/credstore.go`: the credential store with the five-part key, lifetimes, revocation epochs and use-time checks.
- `fixtures/`:
  - two users (alice-red, bob-blue) in two tenants (red, blue);
  - one trusted IdP and one untrusted IdP;
  - two trusted clients (one per trust entry) and one registered client with no trust entry;
  - one service principal;
  - a resource registry with one registered resource that no tenant entry lists;
  - fixture-only keys.
- `model_test.go`: the positive and negative tests listed in tasks.md.

CI: add path filters and a `go vet ./... && go test ./...` step for `docs/spikes/mcp-agent-identity/**` to `.github/workflows/workflow-tests.yml`, mirroring the G0 step.

### 3. Index

Add one line under "Spikes" in `AGENTS.md` pointing at the report, with verdict "pending owner decision".

## Alternatives

- **Resume the gateway and do EMA, client credentials and interceptors there.** Dropped. It contradicts D6, the issue's "no new gateway or authorization plane" and its "Preserve D6". It would also reintroduce the cost recorded in the D6 rationale: a new public hop on a cluster at 60-73 % memory. None of the G1 resume triggers has been recorded on #236.
- **Make the interceptor the policy plane, with per-tool policy expressed as interceptor rules.** Dropped for three reasons. Interceptors are experimental and host support is unknown. A plane that widens access would let request metadata become authority. And it would duplicate `PrincipalAuthz.Apply`. A narrowing-only adapter keeps canonical authorization the sole source of an allow.
- **Write the spike as prose with doc citations only, with no reference model.** Dropped. The exit criteria require "reproducible synthetic positive/negative test evidence". The G0 precedent shows that a stdlib model is cheap, offline and CI-runnable.
- **Let ZITADEL accept the ID-JAG directly, with MCP servers trusting ZITADEL tokens.** Dropped. It conflicts with D2 (mctl-api is the MCP AS, ZITADEL is the IdP behind it). It would also split audit and revocation across two issuers and break the line I `sub = prn_...` contract.

## Platform impact

- **Migrations:** none. No database, gitops, IdP or production configuration change.
- **Backward compatibility:** no runtime is affected. The new Go module is isolated, so G0's `go.mod` and tests are untouched. The CI change adds one path-filtered step.
- **Resource impact:** CI only, a few seconds of `go test`. No cluster resources and no model budget.
- **Risks and mitigations:**
  - *The spike reads as approval.* Mitigation: the report's status line says "proposed, planning only". Every verdict lists its separate owner gate, and no child issue gets `agents:intake`.
  - *Specification maturity is mistaken for host support.* Mitigation: the matrix vocabulary is documented, fixture-tested, live-proven or unknown, and an explicit non-claim forbids promoting a cell without evidence.
  - *A stale inventory.* Mitigation: every row is pinned to a SHA and a retrieval date. Unobserved facts are UNKNOWN. Secret-sourced and live configuration is carried forward as UNKNOWN.
  - *The synthetic store proves less than a database.* The model shows the contract (put-once, epoch compare-and-set) with in-process concurrency under `go test -race`. It proves nothing about Postgres or real replicas, and the report says so.
  - *Fixture keys are mistaken for secrets.* Mitigation: the same README note as G0 states they are public test vectors and sign nothing outside the tests.
  - *Scope overlaps with #416, #426, #374 and #393.* Mitigation: the report's ownership table restates each boundary from the issue body. This spike owns only protocol and security design.
