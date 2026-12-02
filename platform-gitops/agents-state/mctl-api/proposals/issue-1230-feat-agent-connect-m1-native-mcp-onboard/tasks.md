# Tasks: issue-1230-feat-agent-connect-m1-native-mcp-onboard

Prerequisite (not an implementation task): mctlhq/.github#454 research disposition and owner GO on this
proposal. Nothing below enables a flag in production or performs live client setup.

- [ ] 1. Contract audit note — confirm at the implementation SHA where the verified token audience, agent
  run marker and acting principal are exposed on `auth.User` (`internal/auth/principal.go`,
  `provider_localoauth.go`, `oauth_resource.go`), and add a read-only accessor for the audience if none
  exists. — DoD: accessor (if needed) with unit test; a short section in `docs/collaboration.md` naming
  the exact SHA and functions audited.
- [ ] 2. `internal/collab` store: schema (projects, invitations, memberships, grants, events), ULID ids
  with `cprj_`/`cinv_`/`cgr_` prefixes, per-project `FOR UPDATE` transactions, CAS transitions, lazy
  expiry, `authority_revision` increments, idempotency keys, event append. (depends on nothing) — DoD:
  store compiles, Postgres tests (TEST_DATABASE_URL) cover every transition and refusal.
- [ ] 3. `collab.Access` decision function and `allowedOperations` set; owner tenant role re-read through an
  injected interface (adapter over `checkTenantRoleByPrincipal` logic). (depends on 2) — DoD: table tests
  for every deny reason; read errors return errors, never allow.
- [ ] 4. REST handlers `internal/api/handlers_collab.go` with `collabCaller` helper (human principal,
  default audience, no agent/relayed/delegated writes, principal mode required), routes in
  `internal/api/router.go`, 503 when dark, audit helper `auditCollab`, OpenAPI entries. (depends on 1, 3)
  — DoD: handler tests for every route and refusal code in requirements.md.
- [ ] 5. Decide pages `internal/api/collab_decide_page.go` (invitation confirm/accept/decline, grant
  confirm) reusing the deploy approval page mechanics (fresh ZITADEL sign-in, `UserForSignIn`, flow store
  Take, `__Host-` cookie, CSRF, shown-field digest binding). Mounted only with `COLLAB_UI_ENABLED=true`
  and complete options. (depends on 4) — DoD: page tests with a fake ZITADEL covering right/wrong signer,
  replay, expiry and digest mismatch.
- [ ] 6. MCP tools `internal/mcp/collab.go` (5 read, 3 request, 2 revoke/leave) forwarding the caller's
  token; register in `internal/mcp/server.go`; update `TestNewMCPServer_ToolCount` and recorded
  annotation hints; do not touch `docs/portal-allowlist.json`. (depends on 4) — DoD: tool tests pass;
  `go vet`, `golangci-lint` clean.
- [ ] 7. Wiring: `cmd/api/main.go` env (`COLLAB_ENABLED`, `COLLAB_UI_ENABLED`, page client vars),
  `helm/values.yaml` defaults `"false"`, helm golden update. (depends on 4, 5) — DoD: default boot has
  collab dark; helm golden test passes.
- [ ] 8. `docs/collaboration.md`: model, state machines, exact tool/scope matrix, connection instructions
  for Claude Code and Codex against the one `/mcp` URL, onboarding step list with planning targets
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
- [ ] T8. Revocation fence: revoke grant -> revision R+1 and access denied; member leave revokes its
  grants; classification raise above ceiling denies; archive denies; owner losing tenant `owner` role
  denies; unreadable role -> 503.
- [ ] T9. Concurrency: parallel accept vs revoke of one invitation, parallel revoke vs confirm of one
  grant, N parallel revokes — exactly one CAS wins, revision strictly increasing, no duplicate membership
  (run with `-race`).
- [ ] T10. No escalation: agent token and relayed caller of A refused on every write; platform admin
  cannot request or confirm grants but can revoke; no MCP tool reaches a `/collab/` page or confirm
  route (recorded-request assertion like `workitems_test.go` T9).
- [ ] T11. Audience: token minted for the support resource or a downstream resource is refused on collab
  routes.
- [ ] T12. Dark by default: flags off or TENANT_AUTHZ_MODE != principal -> 503 on routes, pages 404,
  `scopes_supported` unchanged, portal allowlist test unchanged.
- [ ] T13. Mutation check: deleting the recipient predicate, the expiry predicate or the revision
  increment from the store SQL makes at least one of T2-T9 fail (documented manual mutation run).

## Rollback

Set `COLLAB_ENABLED=false` and `COLLAB_UI_ENABLED=false` (the defaults): routes answer 503, pages unmount,
and every access check fails closed, so any M2 consumer stops serving. For a code rollback, revert the
release; the five `collab_*` tables are additive and can stay or be dropped manually
(`DROP TABLE collab_events, collab_grants, collab_memberships, collab_invitations, collab_projects`). No
existing table, OAuth scope, tenant membership or portal mapping is changed, so nothing else needs
restoring.
