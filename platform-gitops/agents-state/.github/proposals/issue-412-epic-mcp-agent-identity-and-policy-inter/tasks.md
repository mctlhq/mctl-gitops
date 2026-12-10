# Tasks: issue-412-epic-mcp-agent-identity-and-policy-inter

- [ ] 1. Inventory line I and #236 in `docs/spikes/mcp-agent-identity.md`.
  - Pin mctl-api to a current commit SHA.
  - Re-verify the G0 hook list (`handleOAuthToken` grant types, `resource` binding, `jwtPayload` claims, JWKS/`kid`, `aud` enforcement from mctl-api#805, `OAUTH_MCP_RESOURCES` from mctl-api#1062/#1064).
  - Cover service principals and grants, revocation paths and audit.
  - Inventory the ZITADEL issuer, JWKS, token-exchange and trust-registration capability.

  DoD: every row has an evidence tag, a SHA or path, and a path state (ENABLED, EXCLUDED_BY_SCOPE or UNKNOWN). The mctl-api deployed-config gap from this run is recorded as UNKNOWN unless it is pinned from its real source.
- [ ] 2. Specification pin table for EMA/SEP-990 (ext-auth stable 2026-07-28), SEP-1046 and MCP interceptors.

  DoD: each row has a source URL, commit or revision, retrieval date, maturity label, required server and client behaviour, and the dependent RFCs. No row says "stable" without a pinned source.
- [ ] 3. Compatibility matrix for hosts and SDKs (depends on 2).
  - Seed it from `docs/spikes/agent-client-compatibility/agents.json`.
  - Use the columns EMA client, EMA AS, client credentials, interceptors and authorization-code fallback.

  DoD: every cell is documented, fixture-tested, live-proven or unknown. No live-proven cell exists without a recorded observation.
- [ ] 4. Create the Go module `docs/spikes/mcp-agent-identity/` (`mctl.ai/spikes/mcpagentidentity`, go 1.22, stdlib only) with:
  - `model/{idjag,authserver,principal,downstream,interceptor,client}.go`;
  - `fixtures/` (two users, two tenants, trusted and untrusted IdP and client, a service principal, the resource registry, fixture-only keys);
  - a README that marks the model NON-NORMATIVE.

  DoD: `go vet ./... && go test ./...` passes offline, with no `go.sum` and no network.
- [ ] 5. Positive and negative tests T1-T16 below in `model_test.go` (depends on 4).

  DoD: all tests pass, and at least T3, T6 and T11 are shown to fail when the corresponding check is removed (mutation note in the README).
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

- [ ] T1. Positive Role A: a trusted IdP issues an ID-JAG for alice-red, aud = MCTL AS, resource = a registered audience, and tenant red. The minted token carries `sub=prn_alice`, tenant red, the client and `aud` = that resource, with scope equal to the intersection and `exp <= idjag.exp`.
- [ ] T2. Wrong issuer (untrusted IdP) is refused with reason `issuer_untrusted`.
- [ ] T3. Wrong `aud` is refused with `audience_mismatch`, and a `resource` not in the registry is refused with `resource_unregistered`.
- [ ] T4. An untrusted `client_id` for a trusted issuer is refused with `client_untrusted`.
- [ ] T5. A revoked principal is refused, and the same ID-JAG accepted before revocation cannot be redeemed afterwards.
- [ ] T6. Cross-tenant: an ID-JAG for alice-red that requests tenant blue is refused. No email, group or default-tenant fallback grants access.
- [ ] T7. Replay: a second redemption of the same `jti` is refused. An expired ID-JAG is refused. A removed `kid` is refused after rotation, and a retained `kid` is accepted.
- [ ] T8. Stale grant: a grant removed after the token was minted causes the downstream tool call to be refused at call time.
- [ ] T9. Unsupported IdP or grant: an IdP with no token-exchange support, or an unknown grant type, returns `unsupported_grant_type`. The authorization-code baseline still succeeds.
- [ ] T10. Client credentials: a `private_key_jwt` client gets a service-principal token bound to one tenant and one resource. A shared-secret attempt is refused. A service token cannot call a human-only tool. Disabling a user does not revoke the service token, which is covered by its own rotation test.
- [ ] T11. Interceptor narrowing: an interceptor allow on a tool the canonical policy denies stays denied. An interceptor deny on a canonically allowed tool is denied.
- [ ] T12. Interceptor failure: an error, a timeout or a missing interceptor yields the canonical decision. An unknown tool is denied by default.
- [ ] T13. Metadata is not authority: `_meta` or headers that assert a principal, tenant or role change no decision.
- [ ] T14. Role B: the client obtains an ID-JAG through the token exchange and redeems it at the upstream AS. Credentials for bob-blue are never readable when acting for alice-red. Nothing is passed through: the upstream token is never sent to a different resource.
- [ ] T15. Role B fallback: an upstream without EMA support uses the delegated authorization-code fallback where it is allowed. Otherwise the client fails closed with an explicit error.
- [ ] T16. Hidden and unknown tools return an identical error, as in G0 T7.

## Rollback

All changes are additive documentation, an isolated Go module and one CI step in `.github`. Rollback is a single revert of the PR. It removes the report, the module, the AGENTS.md line and the workflow step. No production, gitops, IdP or database state is touched, so nothing else needs to be undone. If only the CI step misbehaves, revert the `workflow-tests.yml` hunk alone. G0's module and step are unaffected.
