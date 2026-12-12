# MCP agent identity and policy interoperability: evidence-pinned decision spike (EMA/ID-JAG, client credentials, experimental interceptors)

## Context

Epic mctlhq/.github#412 asks for an evaluation of machine identity and optional policy-extension interoperability for MCP. The evaluation must not weaken canonical authorization, so the deliverable is a decision, not an implementation. It covers three protocol tracks:
- Enterprise-Managed Authorization (EMA). This is the stable ext-auth extension rooted in SEP-990, revision 2026-07-28, which uses an Identity Assertion JWT Authorization Grant (ID-JAG). EMA has two roles:
  - Role A: MCTL acts as resource/authorization server and accepts an enterprise-issued ID-JAG.
  - Role B: MCTL Workspace/PA acts as MCP client. It obtains an ID-JAG through RFC 8693 token exchange at the enterprise IdP and redeems it at the upstream authorization server through RFC 7523.
- OAuth Client Credentials for machine identity (SEP-1046).
- Experimental MCP interceptors as an optional policy hook.

EMA discovery is P1. Machine credentials and interceptors are P2. The whole epic is planning only: no DevLoop dispatch of children, no production change, no account linking, no model spend, and no change to existing gates.

The work matters because the platform has already chosen a direction. On 2026-11-15, decision D6 in `docs/plans/mcp-gateway.md` deferred the mctl-owned gateway in favour of "line I": mctl-api as the MCP authorization server that every MCP server also trusts, reached directly through RFC 8707 audiences. Line I was itself paused the same day, after G0a (mctl-api#805) and the I0 slice 1 (mctl-api#1064, empty `OAUTH_MCP_RESOURCES` registry) shipped. Any new grant type or policy hook must fit that line, and must not reopen the gateway or add a second authorization plane. This proposal produces four things:
- an inventory of what exists;
- a pinned status table for the specifications;
- a host/SDK compatibility matrix with explicit evidence levels;
- a stdlib-only synthetic reference model with positive and negative tests.

From these, the spike gives a separate verdict for each role: ADOPT_THIN_ADAPTER, BOUNDED_PILOT or DEFER.

## User stories

- AS the platform owner I WANT one evidence-pinned verdict per role (EMA Role A, EMA Role B, client credentials, interceptors) SO THAT I can authorize or decline each pilot separately, without one decision implying another.
- AS an mctl-api maintainer I WANT a current inventory of the OAuth server: grant types, RFC 8707 audiences, JWKS/`kid`, revocation, service grants and audit. I WANT it pinned to commit SHAs SO THAT any later work item starts from verified state, not from memory.
- AS a security reviewer I WANT reproducible synthetic positive and negative tests SO THAT I can see that canonical per-tool, action-time authorization still decides every call. The tests cover a two-user/two-tenant setup, wrong issuer/audience/resource, a revoked user, an untrusted client, stale grants, an unsupported IdP, replay and credential isolation.
- AS a product owner of Workspace/PA (#416) I WANT the protocol and security design for the client role separated from economics and UX SO THAT the product decision can reuse the client contract without inheriting Workspace grants.
- AS a domain MCP server owner (tg, seerrsense, coolify, alice, projects) I WANT to know whether these mechanisms change my "own door / mctl door" contract SO THAT I do not adopt host-specific behaviour that the platform has not proven.

## Acceptance criteria (EARS)

- WHEN the spike report `docs/spikes/mcp-agent-identity.md` is published THE SYSTEM SHALL give each of four decision units its own verdict from {ADOPT_THIN_ADAPTER, BOUNDED_PILOT, DEFER}. The four units are EMA Role A, EMA Role B, OAuth client credentials (SEP-1046) and experimental interceptors. Each verdict SHALL list the evidence it rests on and the owner gate it still needs.
- WHEN the report states the status of SEP-990/EMA, SEP-1046 or interceptors THE SYSTEM SHALL pin four things for each: the source URL, the specification revision or commit SHA, the retrieval date and a maturity label (stable, draft, experimental or unknown).
- WHEN the report states a fact about mctl-api, ZITADEL or a domain MCP server THE SYSTEM SHALL tag it [CODE], [CONFIG], [DOC], [REF] or [LIVE] and pin the repository commit SHA or gitops path it came from. A fact that could not be observed SHALL be recorded as UNKNOWN, never as absent.
- WHEN the compatibility matrix lists a host or SDK THE SYSTEM SHALL classify each capability cell as documented, fixture-tested, live-proven or unknown. It SHALL NOT promote a cell to live-proven without a recorded live observation.
### Inbound (Role A): one allowed set

- THE SYSTEM SHALL accept an ID-JAG only when exactly one trust entry matches the whole set: enterprise issuer, IdP tenant claim (or its required absence), subject, MCTL tenant, authenticated client and resource. The entry SHALL be selected by issuer, IdP tenant claim and authenticated client; no match or more than one match SHALL be refused. The MCTL tenant SHALL come from the entry and never from the request. The subject SHALL be allowed only through an explicit, existing link (issuer, IdP tenant, `sub`) to an active `prn_` that is a member of that tenant. The entry SHALL name one client and a non-empty list of resources, with no wildcard.
- WHEN a jwt-bearer request arrives THE SYSTEM SHALL require client authentication (`private_key_jwt`) and SHALL refuse the request unless the ID-JAG `client_id` claim equals the authenticated client. A client named only in a form parameter or only in the assertion SHALL NOT count as authenticated.
- WHEN the ID-JAG fails any binding check THE SYSTEM SHALL refuse it with a distinct reason code and mint nothing. The checks cover `typ`, issuer, IdP tenant, signature and key, `aud` (exactly the MCTL authorization server issuer), `client_id`, time claims, `jti`, `resource` (present, exactly one, registered on the server and listed in the entry, and equal to any requested `resource`), subject link, principal status, membership and a non-empty scope intersection. No email, group or default-tenant fallback SHALL grant access.
- WHEN the reference model mints an access token THE SYSTEM SHALL bind it to one principal, one tenant, one client and one resource audience, and SHALL carry the tenant, the scope and the grant that issued it in the token. The scope SHALL be the intersection of what was requested, what the ID-JAG asserts, what the trust entry allows and the principal's current grants. Its `exp` SHALL be the earlier of the ID-JAG's `exp` and the configured access token lifetime. IF that `exp` is not in the future THEN nothing SHALL be minted. No refresh token SHALL be issued.
- THE SYSTEM SHALL list in a trust entry only a resource whose verifiers enforce the token's tenant and scope. It SHALL refuse a resource that carries its own minting policy (admin-only, single-owner Bridge read, or a reserved service resource), because this grant does not reproduce that policy.

### Inbound (Role A): replay, clocks and keys

- THE SYSTEM SHALL record the `jti` of an accepted ID-JAG, keyed by issuer and IdP tenant, with one atomic put-once operation on a store shared by all replicas, after every other check and before any token is minted. Of any number of concurrent redemptions on any replicas, at most one SHALL succeed.
- IF the replay store cannot be read or written THEN THE SYSTEM SHALL answer a server error and mint nothing. A per-process cache SHALL NOT substitute for the shared store.
- THE SYSTEM SHALL keep the record until no replica can still accept the assertion: at least `exp + skew - now + D`, where `skew` is the accepted clock skew and `D` bounds the clock divergence between two replicas. It SHALL refuse an assertion whose lifetime exceeds the configured maximum. `skew`, `D` and the maximum lifetime are stated parameters of the model, not values decided by this spike.
- WHEN the key set of a trusted issuer rotates THE SYSTEM SHALL accept the new and the retained `kid`, refetch at a bounded rate on an unknown `kid`, and refuse a removed `kid` no later than the configured maximum key-set age. IF the key set cannot be fetched and the cached set is older than that age THEN THE SYSTEM SHALL answer a server error, not accept and not report the key as unknown.

### Inbound (Role A): offboarding

- WHEN a principal is disabled, loses tenant membership or has its identity link revoked THE SYSTEM SHALL refuse the next ID-JAG for it, including a fresh one with an unused `jti`. The grant path SHALL read the current state and SHALL NOT use a cached one.
- WHEN a principal is disabled or loses membership after a token was minted THE SYSTEM SHALL refuse its next tool call at a resource server that checks current state. The report SHALL state, for every verifier that does not check it (offline JWKS verification) or that caches it, the maximum time the issued token keeps working.
- WHEN an employee is removed only at the enterprise IdP, with no signal to MCTL, THE SYSTEM SHALL report the residual window as the lifetime of an already issued ID-JAG plus skew. It SHALL NOT report that case as immediate. For the outbound role the window also depends on the reusable IdP credential (see below).

- WHEN the reference model receives a client-credentials request THE SYSTEM SHALL authenticate the client with a private-key JWT assertion, not a shared secret. It SHALL bind the resulting token to a service principal, one tenant, one resource and a scope. A token from that grant SHALL never act as a human principal.
- WHEN a tool call reaches the reference downstream THE SYSTEM SHALL re-evaluate per-tool authorization at call time against current grants. For a token issued by the jwt-bearer or client-credentials grant it SHALL also refuse a target tenant other than the token's tenant and a tool outside the token's scope, and SHALL refuse such a token that lacks either claim. The token's tenant and scope SHALL only narrow. Token scope, interceptor decisions and request metadata SHALL NOT widen what current grants allow.
- IF an interceptor (or any request metadata such as `_meta`, headers or client-asserted tenant) asserts an allow, a principal, a tenant or a role THEN THE SYSTEM SHALL ignore that assertion as authority. An interceptor SHALL only be able to narrow (deny) and never to widen.
- IF an interceptor errors, times out or is absent THEN THE SYSTEM SHALL fall back to the canonical decision: deny-by-default for unknown tools, and the canonical decision unchanged otherwise. It SHALL NOT fall back to allow.
- IF a host does not support EMA or client credentials THEN THE SYSTEM SHALL keep the existing delegated OAuth authorization-code flow (PKCE, CIMD/DCR) unchanged, wherever that flow is allowed today. Otherwise it SHALL fail closed with an explicit unsupported-grant error.

### Outbound (Role B): credential binding, lifetime and revocation

- THE SYSTEM SHALL key every cached upstream credential by all of: principal, MCTL tenant, client id at the upstream, upstream authorization server issuer and resource. A read SHALL require an exact match of all five and SHALL verify them on the returned record. There SHALL be no partial-key, per-user or per-upstream lookup.
- THE SYSTEM SHALL key the enterprise IdP credential used as the RFC 8693 subject token by principal, MCTL tenant, IdP issuer and IdP client id, and SHALL NOT cache an ID-JAG. It SHALL stop using that credential after a configured maximum age counted from the last interactive sign-in, not from the last refresh. Whether the IdP refuses a token exchange for a removed employee SHALL be reported as UNKNOWN until observed; until then the only bound on the IdP-only case is that maximum age plus the upstream token's lifetime.
- THE SYSTEM SHALL send an IdP subject token, an ID-JAG, a refresh token, a client assertion or a revocation request only to an endpoint recorded in tenant-owned outbound configuration for that resource. Discovery metadata MAY confirm the configured authorization server and endpoints and SHALL NOT add or replace them; a mismatch SHALL fail closed with nothing sent. No request that carries a credential SHALL follow a redirect.
- WHEN an upstream access token is used THE SYSTEM SHALL send it only to the resource it was issued for, and SHALL NOT forward it across a redirect to another origin.
- THE SYSTEM SHALL treat a cached access token as usable only until the earlier of its expiry and a configured maximum cache age, minus skew. A response with no expiry SHALL NOT be cached. A refresh token returned for the EMA grant SHALL be discarded.
- BEFORE the first use of a newly obtained credential, and before every later use or refresh, THE SYSTEM SHALL read, without a cache, the current principal status, tenant membership, identity link, connection revocation epoch and outbound configuration. IF any of them cannot be read THEN the credential SHALL NOT be used. The report SHALL state that a request already past this check is not stopped by a later revocation.
- WHEN a principal is disabled or loses membership, a link or connection is revoked, the trust or client configuration is removed, or the upstream rejects the credential THE SYSTEM SHALL delete the matching credentials, stop all refresh and call upstream revocation where it is advertised. A failed or unsupported upstream revocation SHALL be recorded as unknown, with the token's expiry as the residual bound, never as revoked.
- WHEN a revocation and an in-flight token redemption race THE SYSTEM SHALL neither store nor send the credential obtained by the losing redemption, including a credential that would never be cached.
- THE SYSTEM SHALL use delegated OAuth as a fallback only when the upstream authorization server metadata was successfully read, does not advertise the ID-JAG grant profile, and tenant policy allows delegated OAuth for that upstream. A failed or unreadable metadata fetch, a refused token exchange, `invalid_grant`, an offboarded user or an upstream that advertised EMA before and no longer does SHALL fail closed.
- THE SYSTEM SHALL record on each cached credential which grant issued it. A delegated credential SHALL be used or refreshed only while the same fallback conditions still hold, judged on a successful metadata read no older than a configured age. That an upstream has advertised EMA SHALL be remembered in the shared store, so a restart or another replica does not forget it.
- WHILE the epic is in lifecycle `proposed` THE SYSTEM SHALL make no production configuration change, no ZITADEL or IdP trust registration, no account linking, no DevLoop start or `agents:intake` label for child items, and no change to existing MVP or rollout gates.
- WHILE decision D6 stands THE SYSTEM SHALL propose no new gateway, authorization server or policy plane. Every recommended change SHALL attach to an existing component (mctl-api OAuth server, the I0 resource registry, per-server mctl doors).
- WHEN the spike recommends any follow-up THE SYSTEM SHALL describe it as a separately scoped work item with its owner repository, its dependency and its own owner approval gate. It SHALL NOT claim production readiness from specification maturity alone.
- WHEN the reference model's tests run in CI (`.github/workflows/workflow-tests.yml`) THE SYSTEM SHALL execute them offline, with the Go standard library only and fixture-only keys, and every positive and negative case SHALL pass.

## Out of scope

- Implementing any grant type, verifier, interceptor or trust registration in mctl-api, ZITADEL, mctl-agents, Workspace/PA or any domain MCP server.
- Product economics, an optional enterprise-inclusion threshold and UX (owned by #416). ADR coordination (owned by #393). Provider-specific agent-classified OAuth and admin policies such as Google (owned by #426).
- Resuming the gateway (G1-G5 of `roadmap/epics/mcp-gateway.yaml`) or line I items I1-I5. D6 is preserved.
- Enterprise OIDC/SAML federation and SCIM lifecycle (owned by #374, `docs/spikes/enterprise-identity.md`).
- Publishing or editing a roadmap `EpicDefinition` or `SpikeDefinition` manifest for #412. The issue names that as a separate follow-up.
- Live calls against real IdPs, hosts or `api.mctl.ai` that need credentials; live account linking.
- Token passthrough, shared enterprise credentials, or protocol downgrade to get around upstream requirements.

## Open questions

- The mctl-api deployment is declared in mctl-gitops `platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml`. Values that reach the pod through `envFrom` secrets, including `OAUTH_MCP_RESOURCES` if set there, were not read and stay UNKNOWN. Live runtime state was not observed.
- Is the deployed ZITADEL version able to act as the enterprise IdP side (RFC 8693 issuing an ID-JAG) for a synthetic fixture? Or does Role B need an external IdP that is not supported? Assumption: modelled synthetically only, with live support UNKNOWN.
- The current maturity and SDK support of SEP-1046 and of experimental interceptors on the retrieval date are not pinned in the clone. The SEP-pinning task records them, and a verdict cannot rest on an unpinned status.
- Should Role A be offered only to tenants with an existing canonical principal link (explicit provider/issuer/subject)? Or should it also allow just-in-time linking? Assumption: explicit pre-existing link only, with no JIT. This matches `docs/spikes/enterprise-identity.md`.
- ID-JAG draft-04 section 4.4.3 lets a client present the same ID-JAG again to get a new access token. This proposal refuses that: single use, one ID-JAG per token. A host that re-submits will fail. The compatibility matrix records this per host; relaxing it needs an owner decision.
- The acceptable residual windows (ID-JAG lifetime, access token lifetime, key-set age, principal status cache, offline verifiers, upstream token cache age, IdP credential age, metadata age) need an owner choice. The model takes them as parameters and reports the bound. It invents no SLA.
- One trust entry serves one MCTL tenant. An enterprise that needs two MCTL tenants from one issuer needs a second client id. Whether that is acceptable is an owner question.
