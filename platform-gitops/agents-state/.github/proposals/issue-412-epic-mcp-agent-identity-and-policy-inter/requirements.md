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
- WHEN the reference model receives an ID-JAG whose issuer is not in the trust registry, whose `aud` is not the MCTL authorization server, or whose `resource` is not a registered RFC 8707 audience THE SYSTEM SHALL refuse it with a distinct reason code and mint no access token.
- WHEN the reference model receives an ID-JAG whose subject maps to a principal that has been revoked, has no membership in the requested tenant, or belongs to a different tenant THE SYSTEM SHALL refuse it, and SHALL NOT fall back to an email-, group- or default-tenant authority.
- WHEN the reference model receives a replayed ID-JAG (same `jti` within its validity window), an expired one, or one signed with a `kid` that rotation has removed from the trusted JWKS THE SYSTEM SHALL refuse it.
- WHEN the reference model mints an access token from an accepted ID-JAG THE SYSTEM SHALL bind it to one principal, one tenant, one client and one resource audience. The scope SHALL be the intersection of what was requested, what the ID-JAG asserts and the principal's current grants. Its `exp` SHALL be no later than the ID-JAG's.
- WHEN the reference model receives a client-credentials request THE SYSTEM SHALL authenticate the client with a private-key JWT assertion, not a shared secret. It SHALL bind the resulting token to a service principal and one tenant. A token from that grant SHALL never act as a human principal.
- WHEN a tool call reaches the reference downstream THE SYSTEM SHALL re-evaluate per-tool authorization at call time against current grants, independent of any token scope, interceptor decision or request metadata.
- IF an interceptor (or any request metadata such as `_meta`, headers or client-asserted tenant) asserts an allow, a principal, a tenant or a role THEN THE SYSTEM SHALL ignore that assertion as authority. An interceptor SHALL only be able to narrow (deny) and never to widen.
- IF an interceptor errors, times out or is absent THEN THE SYSTEM SHALL fall back to the canonical decision: deny-by-default for unknown tools, and the canonical decision unchanged otherwise. It SHALL NOT fall back to allow.
- IF a host does not support EMA or client credentials THEN THE SYSTEM SHALL keep the existing delegated OAuth authorization-code flow (PKCE, CIMD/DCR) unchanged, wherever that flow is allowed today. Otherwise it SHALL fail closed with an explicit unsupported-grant error.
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

- The deployed mctl-api configuration (enabled grant types, `OAUTH_MCP_RESOURCES` contents, signing algorithm) could not be observed in this run. `mctl_get_service_config admins/mctl-api` returned "service not found", and the gitops services checkout has no `mctl-api` directory. The inventory task must pin it from the mctl-api repository and its own gitops location. Until then it stays UNKNOWN.
- Is the deployed ZITADEL version able to act as the enterprise IdP side (RFC 8693 issuing an ID-JAG) for a synthetic fixture? Or does Role B need an external IdP that is not supported? Assumption: modelled synthetically only, with live support UNKNOWN.
- The current maturity and SDK support of SEP-1046 and of experimental interceptors on the retrieval date are not pinned in the clone. The SEP-pinning task records them, and a verdict cannot rest on an unpinned status.
- Should Role A be offered only to tenants with an existing canonical principal link (explicit provider/issuer/subject)? Or should it also allow just-in-time linking? Assumption: explicit pre-existing link only, with no JIT. This matches `docs/spikes/enterprise-identity.md`.
- The replay-cache scope (per replica or shared) and the acceptable residual window for a revoked user holding a still-valid ID-JAG need an owner choice. Assumption: the model treats both as parameters and reports the bound. It invents no SLA.
