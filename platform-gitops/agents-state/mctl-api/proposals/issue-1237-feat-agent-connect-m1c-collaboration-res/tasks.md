# Tasks: issue-1237-feat-agent-connect-m1c-collaboration-res

Scope is parent task 4 only (parent `tasks.md` of issue-1230, digest `sha256:055d1195...48fb`). No
`cmd/api`, helm, MCP, page, store or OAuth change. Commits carry `Agent:` trailers. Approval for this
slice is digest-bound and is never reused for M1d or M1e.

- [ ] 1. Store seam: add the `CollabStore` interface to `internal/api/interfaces.go` (the M1a methods
  listed in design.md section 1, without the confirm and accept methods), add `Options.CollabStore`, and
  mount `h.collabRoutes(store)` into `opts.Connect.Collab` in `NewRouter` only when `Connect` is set,
  `Collab` is nil and the store is set. Add a compile-time assertion `var _ CollabStore = (*collab.Store)(nil)`.
  — DoD: builds, and `chi.Walk` over the main router finds no `/api/v1/collab` route.
- [ ] 2. `collabCaller` (depends on 1): `decideCollabCaller` as a pure function over `collabCallerView`,
  with the five ordered checks of design.md section 2, plus the HTTP wrapper that writes the code and
  audits. — DoD: unit tests T10a-T10e pass. Each check has its own named test (T13).
- [ ] 3. `auditCollab` and the `collabAuditFields` struct (depends on 1). — DoD: entries carry caller,
  owner and recipient principals separately, project id, the revision after (or the observed revision),
  refusal code and status. Member removal carries `pending_invitations_revoked=not_reported`.
- [ ] 4. Error mapping `collabStoreError` (depends on 1): the table of design.md section 3. — DoD: a table
  test covers every `Err*` in `internal/collab/errors.go`, enumerated with `go/parser`, and unknown
  errors return 503 `collab_store_unavailable` without the error text.
- [ ] 5. Handlers in `internal/api/handlers_collab.go` (depends on 2, 3, 4): the 14 routes of design.md
  section 3. Includes the project pre-read and the own-list pre-read for revokes, the owner/tenant
  forgery check, the tenant-role read for create with no admin pass, `decide_url` from
  `auth.ConnectBaseURL`, admin break-glass only on grant revoke, and the access reason mapping and
  identity view. — DoD: handler tests for every route and every refusal code pass with the fake store.
- [ ] 6. Per-user limiter on `collabRoutes` (depends on 5): 120/min keyed `collab:` +
  `rateLimitSubject`, counting loopback peers. The Connect router's loopback-skipping per-IP limiter is
  left unchanged. — DoD: T18 passes.
- [ ] 7. OpenAPI (depends on 5): 14 paths, schemas and error codes in `internal/openapi/openapi.yaml`.
  — DoD: `internal/openapi` tests pass, and the route/spec parity test T19 passes.
- [ ] 8. Verification (depends on all): `go fmt`, `go vet`, `golangci-lint`, and `go test -p 1 ./...`
  with `TEST_DATABASE_URL` set (Postgres-backed collab handler tests must run, not skip), plus `-race` on
  `./internal/api -run Collab`. Record the T13 manual mutation run in the PR. — DoD: PR description lists
  the commands, the pass/skip counts of the Postgres tests, and the mutation table.

## Tests

Fixtures: principals A (owner of tenant `ta`, non-admin), B (non-admin, not in `ta`), C (unrelated),
an admin principal D, and Connect tokens from `newConnectHarness` style forging. The fake store records
calls. The Postgres tests use the real `collab.Store` over `TEST_DATABASE_URL`, and skip loudly without
it. All requests go through the full Connect router with `Host: connect.mctl.ai` and `Ready: true`,
unless a test says otherwise.

- [ ] T1. (parent T1, HTTP, Postgres) A creates a project in `ta`, requests an invitation for B
  (`decide_url` equals `https://connect.mctl.ai/collab/invitations/<id>`), then the page step is stubbed
  with `store.ConfirmInvitation(A)` and `store.AcceptInvitation(B)`. A requests a grant
  `agent.context.query` for B, the page step is stubbed with `ConfirmGrant(A)`, and B's
  `GET .../access` returns `allowed=true` with revision R. An idempotent replay of each request answers
  200 with the same id.
- [ ] T4. (parent T4, REST part) C, and also A, call `POST /invitations/{B's id}/decline`: 403
  `collab_wrong_recipient`, the state is unchanged, and the audit entry has status `denied`, the caller
  principal and the refusal code. A refused write also leaves a `denied` audit entry.
- [ ] T5. (parent T5) A create body carrying `owner_principal`/`owner_tenant` of C is ignored (owner =
  A, tenant = body `tenant`). B and C requesting an invitation or grant on A's project get 404 (C) or 403
  `collab_not_owner` (B as member). A project-scoped request whose `owner_principal`/`owner_tenant` differs
  from the stored project gets 404. Creating in a tenant the caller does not own gets 403
  `tenant_role_forbidden`. Admin D creating in `ta` gets 403 (no admin pass).
- [ ] T6. (parent T6) C gets 404 on A's project, access check, member removal and grant revoke. C's lists
  of projects, invitations and grants contain none of A's records. B sees only its own grants.
- [ ] T7. (parent T7, HTTP) An operation outside the allowlist gets 422 `collab_operation_not_allowed`
  (grant request) and 200 `allowed=false reason=operation_not_allowed` (access check). A grant on P1 does
  not allow P2. A member without a grant gets `no_grant`. B's Connect token is refused on main tenant,
  service and WorkItem routes (401 `invalid_token`, M1b gate), and B's default-audience token gets 403 or
  404 on `ta` routes after joining.
- [ ] T8. (parent T8, HTTP, Postgres) Revoking a grant returns revision R+1 and access is then denied. A
  member leaving returns the revision and its grants are revoked. Archive returns `project_archived`. When
  the owner loses role `owner`, access returns `owner_role_lost`. An unreadable role (reader error) gives
  503 `collab_role_unavailable` on access and on create, never allow.
- [ ] T10. (parent T10, REST part) An agent run token and a relayed caller of A are refused on every write
  route (403 `collab_audience_refused` through the real router, and 403 `collab_caller_refused` through
  `decideCollabCaller` with a Connect-audience fake view for agent, acting-principal, delegating-agent,
  relay-surface and via-principal variants, as subtests T10a-T10e), and the fake store records no call.
  Admin D cannot create a project in a tenant it does not own (403), or request an invitation or a grant
  on A's project (404, because the admin is not a member), and the fake store records no call. Admin D can revoke a grant (`adminBreakGlass=true` recorded). A walk of `collabRoutes` asserts that
  no route confirms or accepts.
- [ ] T11. (parent T11, REST part) Default, support, Glovo, downstream, audience-less and mixed
  (`connect+default` and similar) tokens on every collab route get 403 `collab_audience_refused`. A unit
  test of `decideCollabCaller` with `IsConnectAudience()=true` but `TokenAudience()` of length 2 is
  refused.
- [ ] T12. (parent T12, REST part) With the real `Collab` handler mounted: not ready gives 503
  `connect_unavailable` on the Connect host. Main or unknown host gives 404 on `/api/v1/collab*`.
  `TENANT_AUTHZ_MODE` not `principal` with `Ready` forced true gives 503 `connect_unavailable` from
  `collabCaller` and no store call. Ready without a store gives 404. The main router walk has no collab
  route.
- [ ] T15. (parent T15, API level) The 11th project gives 409 `collab_limit_projects`. The 21st pending
  invitation gives 409 `collab_limit_pending_invitations`. A second live grant for the tuple gives 409
  `collab_grant_exists`. An expired grant is renewed with 201 and the revision unchanged (Postgres).
  `ErrLimitMembers` maps to 409 `collab_limit_members` (fake store). No quota or classification field
  appears in any response or OpenAPI schema.
- [ ] T13. (parent T13, this slice's predicates; manual mutation run, recorded in the PR) Removing (a)
  the audience check makes `TestCollabCallerRefusesNonConnectAudience` fail. Removing (b) the
  principal-mode check makes `TestCollabCallerRequiresPrincipalMode` fail. Removing (c) the
  agent/relayed/delegated write check makes `TestCollabCallerRefusesAgentRelayedDelegatedWrites` (T10a-e)
  fail. Removing (d) the handler owner check on each owner-only write route makes
  `TestCollabOwnerOnlyWritesNeverReachStore/<route>` fail (the fake store records the call).
- [ ] T17. Error mapping: one subtest per `collab.Err*` asserts the status and code, `ErrArchived` is
  returned only on store paths (decline by the bound recipient on an archived project gives 409, and the
  same request by C gives 403 `collab_wrong_recipient`), and an unknown error gives 503 without its text.
- [ ] T18. Per-user limit: users A and B each send 150 requests from `127.0.0.1` through the Connect
  router. Neither is limited by the per-IP limiter. Each gets 429 `collab_rate_limited` only after its
  own 120, and B's first 120 succeed after A's burst (no cross-user throttling).
- [ ] T19. OpenAPI parity: every `collabRoutes` route has an OpenAPI path and method and the reverse, and
  `internal/openapi` tests pass.
- [ ] T20. Audit content: request, revoke and remove entries carry `caller_principal`,
  `owner_principal`, `recipient_principal`, `project_id`, and `authority_revision` (revokes, archive,
  remove) or `authority_revision_observed` (requests). Member removal carries
  `pending_invitations_revoked=not_reported`.

(T-numbers T17-T20 are local to this slice. Parent T2, T3, T9 and T16 belong to M1a or M1b, page tests
belong to M1d, and T14 belongs to M1b and M1e.)

## Rollback

The slice is dark in production: `configureConnect` keeps `Ready=false` and passes no store, so the
handler is never mounted and the Connect host answers 503. Rollback is a revert of the PR. Nothing in
the store schema, OAuth, the main router, the main MCP registry or gitops changes, so nothing else needs
restoring. If a later slice has enabled Connect, setting `COLLAB_ENABLED=false` (M1e) or leaving
`Options.CollabStore` nil removes the REST surface (404 on a ready host, 503 when not ready).
