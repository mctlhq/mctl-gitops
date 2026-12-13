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
- [ ] 5. Positive and negative tests T1-T35 below in `model_test.go` (depends on 4).

  DoD: all tests pass under `go test -race`. For each of T3, T4, T6, T7, T8, T9, T11, T12, T13, T14, T18, T21, T22, T23, T24, T26, T29, T30, T31, T32, T33, T34 and T35 the README names the check that was removed and the test that then failed.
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

Each negative test asserts the reason code and that nothing was minted, stored or sent. Each also runs a control: the same setup without the defect succeeds (the token is minted, the record is used, the request arrives), so an implementation that always refuses fails.

Inbound binding:
- [ ] T1. Positive: red's trusted IdP issues an ID-JAG for alice-red to red's client, `aud` = MCTL AS, resource listed for red. The token carries `sub=prn_alice`, tenant red, the issuing grant, that client, `aud` = that resource, the intersected scope, `exp` = the earlier of `idjag.exp` and now plus TTL, and there is no refresh token.
- [ ] T2. Untrusted issuer: `issuer_untrusted`. Wrong or unexpected IdP `tenant` claim: `idp_tenant_mismatch`. Wrong `typ`: `typ_invalid`.
- [ ] T3. Wrong or multi-valued `aud`: `audience_mismatch`.
- [ ] T4. Foreign client: no client authentication (`client_unauthenticated`); an authenticated client with no trust entry, and blue's client presenting red's ID-JAG (`client_untrusted`); red's client presenting an ID-JAG whose `client_id` names another client (`client_mismatch`).
- [ ] T5. Unlinked subject, and a subject whose only link is to another issuer or IdP tenant: `subject_unlinked`. No email or group match helps.
- [ ] T6. Foreign tenant: a subject linked under red's issuer and IdP tenant whose principal is a member of blue only is refused (`not_member`); a request parameter naming tenant blue is refused.
- [ ] T7. Foreign resource: a resource listed for blue only, presented through red's entry, and one listed for no tenant (`resource_not_allowed`); an unregistered one (`resource_unregistered`); a requested `resource` differing from the claim (`resource_mismatch`); a missing or multi-valued claim.
- [ ] T8. With one scope allowed by all four inputs, four further scopes are each excluded by exactly one of them (the request, the ID-JAG, the trust entry, the current grants): the token carries only the first. An empty intersection, and a request or ID-JAG without `scope`, are refused.

Replay, clocks and keys:
- [ ] T9. Concurrent redemption of one ID-JAG by many goroutines across two verifier instances sharing one store, each with its own client assertion: exactly one success. One client assertion sent with two different unused ID-JAGs, on either instance: the second is `client_assertion_replayed`.
- [ ] T10. Replay store failing on read or write: server error, nothing minted. An ID-JAG refused by an earlier check does not consume its `jti`.
- [ ] T11. Clock skew: replica A runs fast and B slow, `D` apart. A redeems; B tries the same ID-JAG after the record would have expired without the `D` term but while the assertion still passes B's time checks, and gets `replayed`. No later attempt succeeds. The same schedule with one client assertion and a second, unused ID-JAG is refused for the client assertion. Expired, over-long, `iat`-less and `exp`-not-after-`iat` assertions are refused, as are a future `iat` and, with valid `iat` and `exp`, an `nbf` beyond the skew.
- [ ] T12. Rotation: new and retained `kid` accepted, removed `kid` refused no later than the maximum key-set age. Unknown `kid` floods cause at most one fetch per interval. With a fresh cache, an unknown `kid` whose refetch fails gets a server error, not "unknown key". With a failing fetch and a cache past its maximum age, both a known `kid` and an unknown one get a server error and nothing is minted.

Offboarding:
- [ ] T13. Both verifier instances first redeem successfully for alice-red. After disable on one, a fresh ID-JAG (new `jti`) presented to the other is refused at once; the same for removed membership, a revoked link and a removed trust entry. After each of disable, removal and link revocation is undone, an unused ID-JAG issued before the change or while it lasted is refused, and one issued after the restoration plus skew succeeds.
- [ ] T14. An already issued token, with the status cache of a second resource server warmed before the disable: refused by the instance that handled it at once, accepted by the other until the cache TTL and refused after; accepted by an offline verifier until `exp` and refused after. After re-enable, re-add and re-link, the earlier token stays refused by both instances that check current state (the second at the latest one TTL after the disable), and a newly minted one works.
- [ ] T15. Removed at the IdP only: an unused ID-JAG redeemed just before `exp` yields a token that dies at `exp`; between `exp` and `exp + skew` no token is issued. A new ID-JAG from the same IdP still succeeds, which the report records as no known bound.
- [ ] T16. Stale grant: a grant removed after mint refuses the tool call at call time.

Other grants and policy:
- [ ] T17. Unsupported IdP or grant returns `unsupported_grant_type`; the authorization-code baseline still succeeds.
- [ ] T18. Client credentials: a `private_key_jwt` client gets a service-principal token bound to one tenant, one resource and a scope; a shared secret is refused; the token cannot call a human-only tool; disabling a user does not revoke it. After rotation the old key gets nothing and the earlier token is refused where current state is checked and accepted offline until `exp`; the same after the service principal is disabled and enabled again.
- [ ] T19. Interceptor narrowing: an allow on a canonically denied tool stays denied; a deny on an allowed tool is denied. Error, timeout or absence yields the canonical decision; an unknown tool is denied.
- [ ] T20. `_meta` or headers asserting a principal, tenant or role change no decision. Hidden and unknown tools return an identical error.

Outbound:
- [ ] T21. Credential isolation: a record stored for one (principal, tenant, client, AS, resource) is not returned when any one of the five differs, one case per element, including the same user in another tenant and a foreign audience. The exact key returns it. A record whose stored key disagrees with the lookup key is not used.
- [ ] T22. No pass-through: an upstream token is never sent to another resource or across a redirect to another origin.
- [ ] T23. Lifetime: unusable after `min(exp, received + max_cache_age) - skew`; it is used just before that; a response without expiry is not cached; a refresh token from the EMA grant is discarded.
- [ ] T24. Offboarding: after disable, membership removal, link revocation or config removal, no use, refresh or exchange happens; unreadable state also blocks use. Withdrawing only the grant for one tool, with membership intact, blocks that tool with a cached token while another granted tool on the same resource still works; withdrawing the last grant stops refresh and exchange. After re-enable or re-add no earlier upstream or IdP credential is used. A delegated credential stops being usable and refreshable when policy withdraws the fallback, the upstream gains EMA, a later metadata fetch fails or the EMA record is unreadable.
- [ ] T25. A successful upstream revocation is recorded as revoked for the token it named; a failing or unsupported one as unknown. The bound is the access token expiry only without a refresh token. A refresh token with a fixed absolute expiry gives that expiry plus the access token lifetime; one that rotation extends or that has no verified expiry, or a token without expiry, leaves no bound.
- [ ] T26. A revocation racing an in-flight redemption causes no resource request, for a cacheable and a non-cacheable token. An epoch-changing disconnect leaves no record. A canonical offboarding forced between the write-time check and the write may leave one, which is refused then and after the principal is re-enabled or re-added. After a user disconnect or an upstream rejection, the next call makes no exchange, redirect or resource request on any replica although the IdP credential is valid; after an explicit connect it succeeds with a new record, and a redemption started before the disconnect and finishing after the connect is not used.
- [ ] T27. Fallback happens only for a successfully read metadata document without the ID-JAG profile and a tenant policy allowing delegated OAuth. With all three conditions met the delegated flow succeeds. A failed fetch, an unreadable EMA record, `invalid_grant`, a refused exchange, an offboarded user and a withdrawn profile fail closed, the last also after a configuration edit, a change of authorization server, a restart and on another replica.
- [ ] T28. The IdP subject-token credential is not usable for another principal, tenant, IdP or IdP client, is deleted on offboarding, and is not used past its maximum age since interactive sign-in even when a fake IdP keeps exchanging and refreshing it.

- [ ] T35. Outbound EMA end to end: the client exchanges at the fake IdP, redeems at the configured AS, stores the token under the exact five-part key and completes an authorized tool call at the resource. A second call reuses it. An ID-JAG with the right `resource` and another AS's `aud` is not redeemed.

Token limits, trust and destinations:
- [ ] T29. A principal holding grants in red and blue, with a red token of narrow scope: a blue target and a tool outside the scope are refused although current grants allow them; a token from the new grants without a tenant or scope claim is refused; the authorization-code baseline is unchanged.
- [ ] T30. A trust entry listing an admin-only, Bridge read or reserved resource, or one whose verifiers do not enforce token limits, mints nothing, even for a principal the existing policy would allow.
- [ ] T31. A forged signature under a trusted `iss` and known `kid`, `alg` none or another algorithm, and two trust entries matching one request are all refused.
- [ ] T32. A substituted authorization server in resource metadata, a substituted token or revocation endpoint in AS metadata, and a redirect from each credential-bearing request: the substitute or target receives no request.
- [ ] T33. One authorization server serving two resources returns a token for the other one, at redemption and at refresh: refused whether the response `resource` or the token audience says so, also for a server configured as single-resource. A response with no evidence stores and sends nothing. An ID-JAG naming another resource is not redeemed.
- [ ] T34. A valid access token presented to a second resource where its principal, tenant, scope and current grants would all pass is refused for its audience, for tokens from the new grants and from the authorization-code baseline.

## Approval conditions

The last review of `ffb4fc3ec` left these findings open. The owner decided to carry them as conditions of approval instead of revising the model again. They override conflicting text above. Tasks 4, 5 and 7 are not done until each one is met.

- **C1 (P1), restoration cut-off.** The ID-JAG cut-off after a revocation change must cover the largest modelled offset between the issuer clock and the clock that stamps the record (at least `skew + D`), stated as a parameter. `change_time + skew` alone is not enough. Test a restoration at the worst-case offset.
- **C2 (P1), credential ownership at acquisition.** A credential obtained by sign-in, token exchange or a delegated callback is stored only if its verified subject is linked to the canonical principal that started the transaction, and the response is bound to that transaction. Add a swapped-user acquisition test, including the delegated fallback.
- **C3 (P2), IdP credential revocation domain.** The IdP credential has no resource in its key, so it must not carry a resource's connection epoch. It records the revocation generation and its own epoch per (principal, tenant, IdP issuer, IdP client id). Disconnecting one resource must not invalidate it for another. Test two resources that share an IdP client through disconnect and reconnect.
- **C4 (P2), concurrent client assertion replay.** Race one client assertion with two distinct valid ID-JAGs on both replicas: exactly one issuance.
- **C5 (P2), inbound token passthrough.** Give the inbound bearer token a distinct fixture value and assert that it is absent from every outbound request, headers and bodies included.
- **C6 (P2), current-state correction.** At `mctl-api@106b123c` the revocation of refresh sessions after a principal disable is best effort (`internal/api/handlers_identity_link.go`): the disable succeeds even if it fails, and those sessions then renew into refused tokens. The inventory and the residual-access table record that failure path.

## Rollback

All changes are additive documentation, an isolated Go module and one CI step in `.github`. Rollback is a single revert of the PR. It removes the report, the module, the AGENTS.md line and the workflow step. No production, gitops, IdP or database state is touched, so nothing else needs to be undone. If only the CI step misbehaves, revert the `workflow-tests.yml` hunk alone. G0's module and step are unaffected.
