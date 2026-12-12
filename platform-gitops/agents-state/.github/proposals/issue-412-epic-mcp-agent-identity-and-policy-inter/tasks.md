# Tasks: issue-412-epic-mcp-agent-identity-and-policy-inter

- [ ] 1. Inventory line I and #236 in `docs/spikes/mcp-agent-identity.md`.
  - Pin mctl-api to a current commit SHA.
  - Re-verify the G0 hook list (`handleOAuthToken` grant types, `resource` binding, `jwtPayload` claims, JWKS/`kid`, `aud` enforcement from mctl-api#805, `OAUTH_MCP_RESOURCES` from mctl-api#1062/#1064).
  - Cover service principals and grants, revocation paths and audit.
  - Cover the access token claims and per-resource minting policies, and which verifiers would enforce a tenant and scope limit.
  - Cover the principal status cache across replicas, the shared one-time `jti` store and which resource servers check current state or only verify offline.
  - Inventory the ZITADEL issuer, JWKS, token-exchange and trust-registration capability.

  DoD: every row has an evidence tag, a SHA or path, and a path state (ENABLED, EXCLUDED_BY_SCOPE or UNKNOWN). The mctl-api deployed-config gap from this run is recorded as UNKNOWN unless it is pinned from its real source.
- [ ] 2. Specification pin table for EMA/SEP-990 (ext-auth stable 2026-07-28), SEP-1046 and MCP interceptors.

  DoD: each row has a source URL, commit or revision, retrieval date, maturity label, required server and client behaviour, and the dependent RFCs. No row says "stable" without a pinned source.
- [ ] 3. Compatibility matrix for hosts and SDKs (depends on 2).
  - Seed it from `docs/spikes/agent-client-compatibility/agents.json`.
  - Use the columns EMA client, EMA AS, client credentials, interceptors and authorization-code fallback.

  DoD: every cell is documented, fixture-tested, live-proven or unknown. No live-proven cell exists without a recorded observation.
- [ ] 4. Create the Go module `docs/spikes/mcp-agent-identity/` (`mctl.ai/spikes/mcpagentidentity`, go 1.22, stdlib only) with:
  - `model/{idjag,keys,replay,authserver,principal,downstream,interceptor,client,credstore}.go`;
  - `fixtures/` (two users, two tenants, trusted and untrusted IdP, the clients listed in design.md, a service principal, the resource registry, fixture-only keys);
  - a README that marks the model NON-NORMATIVE.

  DoD: `go vet ./... && go test ./...` passes offline, with no `go.sum` and no network.
- [ ] 5. Positive and negative tests T1-T34 below in `model_test.go` (depends on 4).

  DoD: all tests pass under `go test -race`. For each of T3, T4, T6, T7, T8, T9, T11, T12, T18, T21, T22, T23, T26, T29, T30, T31, T32, T33 and T34 the README names the check that was removed and the test that then failed.
- [ ] 6. CI wiring in `.github/workflows/workflow-tests.yml` (depends on 4): add `docs/spikes/mcp-agent-identity/**` to both path filters, plus a setup-go step and a `go vet` and `go test` step.

  DoD: the workflow runs the new module on a PR that touches it, and the G0 step is unchanged.
- [ ] 7. Role designs and verdicts in the report (depends on 1, 2, 3, 5).
  - One verdict for each of EMA Role A, EMA Role B, client credentials and interceptors, from {ADOPT_THIN_ADAPTER, BOUNDED_PILOT, DEFER}.
  - Each verdict gives its evidence, incremental cost and dependencies, and its separate owner gate.
  - An ownership table covers #412, #416, #393, #426 and #374.

  DoD: no verdict proposes a new gateway, AS or policy plane. D6 is cited as preserved. No production-readiness claim is made.
- [ ] 8. Scoped follow-up list in the report (depends on 7).

  DoD: each item names its repository, dependency and approval gate. None is filed as an issue or labelled `agents:intake` by this proposal.
- [ ] 9. Add a one-line entry for the report under "Spikes" in `AGENTS.md` (depends on 7).

  DoD: the entry states "proposed; verdicts pending owner decision".

## Tests

Each negative test asserts the reason code and that nothing was minted, stored or sent.

Inbound binding:
- [ ] T1. Positive: red's trusted IdP issues an ID-JAG for alice-red to red's client, `aud` = MCTL AS, resource listed for red. The token carries `sub=prn_alice`, tenant red, the issuing grant, that client, `aud` = that resource, the intersected scope, `exp` = the earlier of `idjag.exp` and now plus TTL, and there is no refresh token.
- [ ] T2. Untrusted issuer: `issuer_untrusted`. Wrong or unexpected IdP `tenant` claim: `idp_tenant_mismatch`. Wrong `typ`: `typ_invalid`.
- [ ] T3. Wrong or multi-valued `aud`: `audience_mismatch`.
- [ ] T4. Foreign client: no client authentication (`client_unauthenticated`); an authenticated client with no trust entry, and blue's client presenting red's ID-JAG (`client_untrusted`); red's client presenting an ID-JAG whose `client_id` names another client (`client_mismatch`).
- [ ] T5. Unlinked subject, and a subject whose only link is to another issuer or IdP tenant: `subject_unlinked`. No email or group match helps.
- [ ] T6. Foreign tenant: a subject linked under red's issuer and IdP tenant whose principal is a member of blue only is refused (`not_member`); a request parameter naming tenant blue is refused.
- [ ] T7. Foreign resource: a resource listed for blue only, presented through red's entry, and one listed for no tenant (`resource_not_allowed`); an unregistered one (`resource_unregistered`); a requested `resource` differing from the claim (`resource_mismatch`); a missing or multi-valued claim.
- [ ] T8. Empty scope intersection is refused; a scope outside the trust entry never appears in a token; nor does a scope that the request, the ID-JAG and the entry all allow but the principal's current grants deny.

Replay, clocks and keys:
- [ ] T9. Concurrent redemption of one ID-JAG by many goroutines across two verifier instances sharing one store, each with its own client assertion: exactly one success.
- [ ] T10. Replay store failing on read or write: server error, nothing minted. An ID-JAG refused by an earlier check does not consume its `jti`.
- [ ] T11. Clock skew: replica A runs fast and B slow, `D` apart. A redeems; B tries the same ID-JAG after the record would have expired without the `D` term but while the assertion still passes B's time checks, and gets `replayed`. No later attempt succeeds. Expired, over-long and `iat`-less assertions are refused, as are a future `iat` and, with valid `iat` and `exp`, an `nbf` beyond the skew.
- [ ] T12. Rotation: new and retained `kid` accepted, removed `kid` refused no later than the maximum key-set age. Unknown `kid` floods cause at most one fetch per interval. With a failing fetch and a cache past its maximum age, both a known `kid` and an unknown one get a server error and nothing is minted.

Offboarding:
- [ ] T13. Both verifier instances first redeem successfully for alice-red. After disable on one, a fresh ID-JAG (new `jti`) presented to the other is refused at once; the same for removed membership and a revoked link.
- [ ] T14. An already issued token, with the status cache of a second resource server warmed before the disable: refused by the instance that handled it at once, accepted by the other until the cache TTL and refused after; accepted by an offline verifier until `exp` and refused after.
- [ ] T15. Removed at the IdP only: an unused ID-JAG redeemed just before `exp` yields a token that dies at `exp`; between `exp` and `exp + skew` no token is issued.
- [ ] T16. Stale grant: a grant removed after mint refuses the tool call at call time.

Other grants and policy:
- [ ] T17. Unsupported IdP or grant returns `unsupported_grant_type`; the authorization-code baseline still succeeds.
- [ ] T18. Client credentials: a `private_key_jwt` client gets a service-principal token bound to one tenant, one resource and a scope; a shared secret is refused; the token cannot call a human-only tool; disabling a user does not revoke it, and credential rotation does.
- [ ] T19. Interceptor narrowing: an allow on a canonically denied tool stays denied; a deny on an allowed tool is denied. Error, timeout or absence yields the canonical decision; an unknown tool is denied.
- [ ] T20. `_meta` or headers asserting a principal, tenant or role change no decision. Hidden and unknown tools return an identical error.

Outbound:
- [ ] T21. Credential isolation: a record stored for one (principal, tenant, client, AS, resource) is not returned when any one of the five differs, one case per element, including the same user in another tenant and a foreign audience. A record whose stored key disagrees with the lookup key is not used.
- [ ] T22. No pass-through: an upstream token is never sent to another resource or across a redirect to another origin.
- [ ] T23. Lifetime: unusable after `min(exp, received + max_cache_age) - skew`; a response without expiry is not cached; a refresh token from the EMA grant is discarded.
- [ ] T24. Offboarding: after disable, membership removal, link revocation or config removal, no use and no refresh happens; unreadable state also blocks use. A delegated credential stops being usable and refreshable when policy withdraws the fallback or the upstream gains EMA.
- [ ] T25. Upstream revocation failing or unsupported is recorded as unknown, never as revoked. The bound is the access token expiry only without a refresh token; a refresh token that outlives the access token, or a token without expiry, leaves no bound.
- [ ] T26. A revocation racing an in-flight redemption causes no resource request, for a cacheable and a non-cacheable token. An epoch-changing disconnect leaves no record. A canonical offboarding forced between the write-time check and the write may leave one, which is refused then and after the principal is re-enabled or re-added.
- [ ] T27. Fallback happens only for a successfully read metadata document without the ID-JAG profile and a tenant policy allowing delegated OAuth. A failed fetch, `invalid_grant`, a refused exchange, an offboarded user and a withdrawn profile fail closed, the last also after a configuration edit, a change of authorization server, a restart and on another replica.
- [ ] T28. The IdP subject-token credential is not usable for another principal, tenant, IdP or IdP client, is deleted on offboarding, and is not used past its maximum age since interactive sign-in even when a fake IdP keeps exchanging and refreshing it.

Token limits, trust and destinations:
- [ ] T29. A principal holding grants in red and blue, with a red token of narrow scope: a blue target and a tool outside the scope are refused although current grants allow them; a token from the new grants without a tenant or scope claim is refused; the authorization-code baseline is unchanged.
- [ ] T30. A trust entry listing an admin-only, Bridge read or reserved resource, or one whose verifiers do not enforce token limits, mints nothing, even for a principal the existing policy would allow.
- [ ] T31. A forged signature under a trusted `iss` and known `kid`, `alg` none or another algorithm, and two trust entries matching one request are all refused.
- [ ] T32. A substituted authorization server in resource metadata, a substituted token or revocation endpoint in AS metadata, and a redirect from each credential-bearing request: the substitute or target receives no request.
- [ ] T33. One authorization server serving two resources returns a token for the other one, at redemption and at refresh: refused whether the response `resource` or the token audience says so, also for a server configured as single-resource. A response with no evidence stores and sends nothing. An ID-JAG naming another resource is not redeemed.
- [ ] T34. A valid access token presented to a second resource where its principal, tenant, scope and current grants would all pass is refused for its audience, for tokens from the new grants and from the authorization-code baseline.

## Rollback

All changes are additive documentation, an isolated Go module and one CI step in `.github`. Rollback is a single revert of the PR. It removes the report, the module, the AGENTS.md line and the workflow step. No production, gitops, IdP or database state is touched, so nothing else needs to be undone. If only the CI step misbehaves, revert the `workflow-tests.yml` hunk alone. G0's module and step are unaffected.
