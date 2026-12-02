# Tasks: issue-1230-feat-agent-connect-m1-native-mcp-onboard

Prerequisite (not an implementation task): mctlhq/.github#454 research disposition and owner GO on this
proposal. Nothing below enables a flag in production or performs live client setup.

- [ ] 1. Contract audit note — confirm at the implementation SHA where the verified token audience, agent run marker and acting principal are exposed on `auth.User` (`internal/auth/principal.go`, `provider_localoauth.go`, `oauth_resource.go`), how the HTTP stack routes by Host, and add a read-only accessor for the audience if none exists. — DoD: accessor (if needed) with unit test; a short section in `docs/collaboration.md` naming
  the exact SHA and functions audited.
- [ ] 2. `internal/collab` store: schema (projects, invitations, memberships, grants, events), ULID ids
  with `cprj_`/`cinv_`/`cgr_` prefixes, per-project `FOR UPDATE` transactions, CAS transitions, lazy
  expiry, `authority_revision` increments, idempotency keys, event append. (depends on nothing) — DoD:
  store compiles, Postgres tests (TEST_DATABASE_URL) cover every transition and refusal.
- [ ] 3. `collab.Access` decision function and `allowedOperations` set; owner tenant role re-read through an
  injected interface (adapter over `checkTenantRoleByPrincipal` logic). (depends on 2) — DoD: table tests
  for every deny reason; read errors return errors, never allow.
- [ ] 4. REST handlers `internal/api/handlers_collab.go` with `collabCaller` helper (human principal, exact singleton Connect audience, no agent/relayed/delegated writes, principal mode required), routes in `internal/api/router.go` including `GET /api/v1/collab/identity`, 503 when dark, audit helper `auditCollab`, OpenAPI entries. (depends on 1, 3)
  — DoD: handler tests for every route and refusal code in requirements.md.
- [ ] 5. Decide pages `internal/api/collab_decide_page.go` (invitation confirm/accept/decline, grant
  confirm) reusing the deploy approval page mechanics (fresh ZITADEL sign-in, `UserForSignIn`, flow store
  Take, `__Host-` cookie, CSRF, shown-field digest binding). Mounted only with `COLLAB_UI_ENABLED=true`
  and complete options. (depends on 4) — DoD: page tests with a fake ZITADEL covering right/wrong signer,
  replay, expiry and digest mismatch.
- [ ] 2b. Connect endpoint and isolated registry: add the Connect resource and audience to `ResolveResource`, protected-resource metadata (root alias and `/mcp`, identical resource, no authorization-server metadata on the Connect host) and the reserved-host wrapper that also covers the decide pages and callback, host selection of a second MCP server instance, and the both-direction audience guards (design section 6). No new scope, issuer, service or DB; no DNS or ingress change. Includes: the exact-singleton Connect branch in the `oauth_server.go` audience switch and the refusal of Connect inside the default branch; `connectAudienceGate` modeled on `glovoAudienceGate`; `withConnectHost` modeled on `withGlovoBasketHost`; 401 `WWW-Authenticate` resource_metadata and Connect protected-resource metadata with the canonical issuer; resource preservation and mismatch refusal on code exchange and refresh; `invalid_target` while disabled; verified identity preserved to `auth.User` (design section 6). (depends on 1) — DoD: tests T11, T14 and T16 pass over real HTTP dispatch (tool call to loopback REST success, wrong-audience refusal); main registry and `TestNewMCPServer_ToolCount` unchanged.
- [ ] 6. MCP tools `internal/mcp/collab.go` (6 read, 3 request, 2 revoke/leave) forwarding the caller's token; register ONLY in the Connect registry from task 2b; do not touch `docs/portal-allowlist.json`. (depends on 2b, 4) — DoD: tool tests pass;
  `go vet`, `golangci-lint` clean; tool-to-REST calls use the loopback contract in design section 6 (fixed internal destination, `request.Host` set to the reserved Connect hostname, caller's Connect bearer, no public DNS).
- [ ] 7. Wiring: `cmd/api/main.go` env (`COLLAB_ENABLED`, `COLLAB_UI_ENABLED`, page client vars; the Connect host is a code constant, not a setting), `helm/values.yaml` defaults `"false"`, helm golden update; absolute `decide_url` built from the canonical Connect base constant; startup refuses a host collision with the main or Glovo basket host and logs one line when Connect is dark. (depends on 2b, 4, 5) — DoD: default boot has
  collab dark; helm golden test passes.
- [ ] 8. `docs/collaboration.md`: model, state machines, exact tool/scope matrix, connection instructions for Claude Code and Codex against `https://connect.mctl.ai/mcp`, onboarding step list with planning targets
  (<=6 steps, <=15 minutes, explicitly unmeasured), and the M2/M3 fence contract (`Access` +
  `authority_revision`). (depends on 6) — DoD: reviewed doc; no claim of measured results.
- [ ] 9. Pilot record template (versions, consent prompts, steps, time) to be filled only after separate
  release and pilot GO. (depends on 8) — DoD: template committed under `docs/`; no live run performed.

## Tests

All offline; Postgres-backed ones use TEST_DATABASE_URL with `go test -p 1`. Principals: A (owner of
tenant ta, non-admin), B (non-admin, no membership in ta), C (unrelated non-admin), plus an agent run
token of A and a relayed caller for A.

- [ ] T1. Happy path: A creates project in ta, requests invitation for B, confirms on page as A, B accepts
  on page as B, A requests grant `agent.context.query` for B, confirms; B's access check allowed with
  revision R.
- [ ] T2. Invitation replay: second accept of an accepted invitation refused; second confirm refused.
- [ ] T3. Expiry: accept and confirm after `expires_at` refused; grant past expiry denies access.
- [ ] T4. Wrong recipient: C (and A) signing in on B's invitation is refused; state unchanged; `denied`
  audit written.
- [ ] T5. Forged owner/tenant: create with a body owner principal is ignored (owner = caller); B or C
  requesting invitation/grant on A's project gets 403/404; tenant ta not owned by caller -> 403
  `tenant_role_forbidden`.
- [ ] T6. Unauthorized visibility: C gets 404 on A's project, invitations, grants and access check; B
  sees only its own grants.
- [ ] T7. Scope: operation not in allowlist refused; grant on project P1 does not allow P2; membership
  without grant denies; B gets 403/404 on ta's tenant, service and WorkItem routes after joining.
- [ ] T8. Revocation fence: revoke grant -> revision R+1 and access denied; member leave revokes its grants; archive denies; owner losing tenant `owner` role
  denies; unreadable role -> 503.
- [ ] T9. Concurrency: parallel accept vs revoke of one invitation, parallel revoke vs confirm of one
  grant, N parallel revokes — exactly one CAS wins, revision strictly increasing, no duplicate membership
  (run with `-race`).
- [ ] T10. No escalation: agent token and relayed caller of A refused on every write; platform admin
  cannot request or confirm grants but can revoke; no MCP tool reaches a `/collab/` page or confirm
  route (recorded-request assertion like `workitems_test.go` T9).
- [ ] T11. Audience, both directions: a token minted for the default API audience (including an admin principal), the support resource or a downstream resource is refused on collab routes and on the Connect registry; a Connect-audience token is refused on every main API route and main MCP tool.
- [ ] T12. Dark by default (follows the design section 6 routing table): flags off or TENANT_AUTHZ_MODE != principal -> every Connect-host request, including `/api/v1/collab/*`, decide pages and callback, 503 `connect_unavailable`; `/api/v1/collab/*` and pages on any other host 404; Connect ready: other paths on the Connect host 404;
  `scopes_supported` unchanged, portal allowlist test unchanged; there is no main-registry or main-route fallback while Connect is not ready; an unknown Host gains no authority; `Host: connect.mctl.ai:443` is normalized, any other port on the reserved hostname answers 400 and never reaches the main router; the Connect resource is refused at mint and refresh.
- [ ] T13. Mutation check: deleting the recipient predicate, the expiry predicate or the revision increment from the store SQL, or the audience check on either side, makes at least one of T2-T9, T11 or T14 fail (documented manual mutation run).
- [ ] T14. Isolated registry and Host independence: the Connect registry lists exactly the eleven collaboration tools and none of the main tools; the main registry lists none of them; a spoofed Host header with a wrong-audience token is refused; the right token on a wrong Host never reaches the other registry's tools; an actual tool-to-REST HTTP round trip succeeds over the loopback contract before any DNS exists and is refused with a wrong-audience token or a wrong Host.
- [ ] T15. Fixed limits: the 11th project per owner is refused; 20 pending invitations on one project are possible and the 21st is refused (expired invitations excluded from the count); pending invitations do not consume member slots; two concurrent accepts at 9 active members cannot both succeed and the refused one stays pending; including N concurrent creates at cap-1 (exactly one succeeds), a second active or pending grant for the same (project, grantee, operation) is refused, an expired pending or active grant is retired under the project lock so renewal succeeds (regression test, revision unchanged), ; no quota or classification field exists in schema, API or tool output.
- [ ] T16. Discovery and token lifecycle: 401 with the exact `resource_metadata` hint on the Connect host; the root and `/mcp` protected-resource documents on the Connect host advertise the identical resource and canonical issuer, `ResolveResource` accepts exactly that value and refuses `https://connect.mctl.ai`, and no authorization-server metadata is served on the Connect host; existing API, support and Glovo discovery documents unchanged; signed tokens with mixed (`[connect, default]`, `[connect, support]`, `[connect, glovo]`), missing and empty audiences refused; authorization-code and refresh preserve the resource and a mismatch is refused; Connect resource refused at mint and refresh while disabled.
- [ ] T17. Decide pages and host binding: per the routing table: `/collab/...` and the callback answer 404 on the main host and on unknown hosts, 503 `connect_unavailable` on the Connect host while Connect is not ready, and 404 on the Connect host when ready with the UI flag off; `decide_url` ignores a forged `Host` or `X-Forwarded-Host`; the `__Host-` cookie and ZITADEL callback bind to the Connect host; no bearer route confirms an invitation or grant.

## Rollback

Set `COLLAB_ENABLED=false` and `COLLAB_UI_ENABLED=false` (the defaults): the Connect host answers 503 `connect_unavailable`, other hosts answer 404, pages unmount,
and every access check fails closed, so any M2 consumer stops serving. For a code rollback, revert the
release; the five `collab_*` tables are additive and can stay or be dropped manually
(`DROP TABLE collab_events, collab_grants, collab_memberships, collab_invitations, collab_projects`). No
existing table, OAuth scope, tenant membership or portal mapping is changed, so nothing else needs
restoring.
