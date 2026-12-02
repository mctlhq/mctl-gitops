# Design: issue-1230-feat-agent-connect-m1-native-mcp-onboard

## Current state

Audited at mctl-api `6655fe204903aa05ebf74a99b83889161240c3c5` (2026-12-01).

Identity and OAuth
- `internal/auth/oauth_server.go`, `internal/api/oauth_handlers.go`: mctl-api is its own OAuth 2.1
  authorization server (authorize, token, revoke, DCR/CIMD client ids in `internal/auth/oauth_cimd.go`,
  `clientstore/`). The only advertised scope is `oauthScope = "mctl"` (`oauth_handlers.go:64`). RFC 9728
  protected-resource metadata is served at `/.well-known/oauth-protected-resource` and its `/mcp` alias
  (`router.go`), which is what native clients (Claude Code, Codex) discover.
- `internal/auth/oauth_resource.go` `ResolveResource`: RFC 8707 resource values map to the default access
  audience (this API, its base URL or `/mcp`), the support resource, or a registered downstream resource
  (Glovo); anything else is `invalid_target`. So one remote MCP URL with per-user OAuth already exists.
- `internal/principals/store.go`: canonical principals (`prn_` + ULID, `kind` human/agent/service) and
  `external_identities` (provider, issuer, subject). `internal/auth/signin_user.go` `UserForSignIn`
  resolves an interactive sign-in to the same principal its bearer would resolve to.

Tenant authorization
- `internal/auth/principal_authz.go` (`TENANT_AUTHZ_MODE=principal`): a human's tenants are the GitOps
  `members[].principalId` list; platform admin is `ADMIN_PRINCIPALS` only; relayed/delegated callers are
  never admin. `User.Groups` is replaced from GitOps membership. Unreadable membership is 503, never
  "member of nothing".
- `internal/api/tenant_role.go` `checkTenantRoleByPrincipal` / `requireTenantRole` and
  `docs/tenant-roles.md`: roles viewer < developer < owner; reads are membership-gated only.
- There is no collaboration, project or cross-tenant sharing concept anywhere in the code
  (no matches for collaboration/invitation outside signup and Glovo).

Trusted human decisions
- `internal/api/deploy_approval_page.go` (mctl-api#1026), `glovo_basket_approval_page.go`,
  `handlers_devloop_decide.go`, `release_approval_page.go`: server-rendered pages, mounted only when
  configured, that make the person sign in to ZITADEL fresh (prompt=login, max_age=0, PKCE, nonce),
  resolve them with `auth.UserForSignIn`, show exactly what is decided and decide on a CSRF-protected
  confirm. Challenges live in the OAuth flow store (`internal/auth/flowstore`) consumed with atomic Take.
  The design comment states the key reason: an MCP session carries its person's own principal, so no
  bearer check can tell an agent from the person; only a fresh interactive sign-in can.
- `internal/workitems/action_approvals.go` (`aar_`): pending -> approved|denied -> consumed state machine,
  lazy expiry, compare-and-set consume, self-decision refusal. A pattern, not reused as storage here
  (its deciders are platform admins per #571).

MCP surface
- `internal/mcp/server.go`: tools are registered with `srv.AddTool(...)`; tools are thin wrappers over REST
  that forward the caller's own token (`internal/mcp/workitems.go` header comment), so authorization is
  the API's. `internal/mcp/server_test.go` `TestNewMCPServer_ToolCount` pins the tool count.
- `internal/mcp/agent_scope.go`: scoped agent run tokens can call only the tools their scope names.
- `docs/portal-allowlist.json` + `internal/mcp/portal_allowlist_test.go`: shared-portal exposure requires
  an owner-decision reference.
- mctl-api#868 (`internal/mcp/workitems_test.go` T9): WorkItem create/append/list over MCP are provenance
  only, for the same principal; reused here only as the pattern "MCP tool cannot reach an authorizing
  route".

Storage and audit
- Postgres stores create their own schema with `CREATE TABLE IF NOT EXISTS` at start-up
  (`internal/workitems/store.go`, `internal/principals/store.go`, `internal/lifecycle/store.go`) over the
  shared pool (`internal/pgshared`). Audit entries go through `internal/audit` with per-feature helpers
  (`auditDeployPage` in `deploy_approval_page.go`).
- Feature gates are env vars read in `cmd/api/main.go` (for example `DEPLOY_APPROVAL_UI_ENABLED`), with
  defaults in `helm/values.yaml` (`TENANT_AUTHZ_MODE: ""` there).

Deployed state checked:
- `mctl_get_service_config team=admins service=mctl-api`: error "service not found: admins/mctl-api".
- `mctl_get_service_status team=admins service=mctl-api`: ArgoCD application `admins-mctl-api` not found.
- `mctl_list_services team=admins`: complete list of 8 catalogue services; mctl-api is not among them
  (it is deployed outside the tenant service catalogue).
- `$MCTL_GITOPS_ROOT/services/*/mctl-api/values.yaml`: no such path in this checkout.
- Result: mctl-api's deployed env (TENANT_AUTHZ_MODE, ZITADEL page clients, which approval pages are
  enabled, public base URL) could not be observed. This is a gap, not an absence; see Open questions.
  The design therefore depends only on code defaults and keeps every new feature behind new flags.

## Proposed solution

### 1. New package `internal/collab` (store + domain)

Postgres schema created at start-up, same style as `workitems/store.go`:

- `collab_projects`: `id` (`cprj_` + ULID), `owner_principal`, `owner_tenant`, `title`,
  `classification` (`internal|confidential|restricted`), `authority_revision BIGINT NOT NULL DEFAULT 1`,
  `created_at`, `archived_at`.
- `collab_invitations`: `id` (`cinv_`), `project_id`, `inviter_principal`, `recipient_principal`,
  `state` (`pending_owner|pending_recipient|accepted|declined|revoked`), `expires_at`, `decided_at`,
  `accepted_at`, `idempotency_key`, `UNIQUE (inviter_principal, idempotency_key)`. Expiry is lazy (derived
  at read and in every CAS predicate), like action approvals.
- `collab_memberships`: `(project_id, principal_id)` primary key, `state` (`active|removed`),
  `invitation_id`, `created_at`, `removed_at`. Role is implicit `collaborator`; there is no column that
  could hold `owner` or `admin`.
- `collab_grants`: `id` (`cgr_`), `project_id`, `grantee_principal`, `operation`, `state`
  (`pending_owner|active|revoked`), `expires_at`, `daily_quota`, `classification_ceiling`,
  `granted_by`, `activated_revision`, `idempotency_key`, timestamps.
- `collab_events`: append-only (`project_id`, `seq`, `kind`, `actor_principal`, `owner_principal`,
  `recipient_principal`, `revision_after`, `detail JSONB`, `created_at`).

Every mutation runs in one transaction that first takes `SELECT ... FROM collab_projects WHERE id=$1 FOR
UPDATE`, applies a compare-and-set on the child row (state + expiry + bound principals in the `WHERE`),
increments `authority_revision` when authority shrinks or changes, and appends a `collab_events` row. This
serializes concurrent changes per project and makes the revision strictly monotonic.

Domain function `Access(ctx, projectID, callerPrincipal, operation, now) (Decision, error)` returns
`{allowed, reason, authority_revision, grant_id, expires_at, classification}`. It is the single fence M2/M3
call before and (by comparing revision) after a data read. An unreadable store or an unreadable owner
tenant role returns an error, which callers map to 503, never to allow.

`allowedOperations = {"agent.context.query"}` is a constant set.

### 2. REST routes (`internal/api/handlers_collab.go`), mounted in the authenticated group

All return 503 `collab_unavailable` unless `COLLAB_ENABLED=true` and the store is wired.

| Route | Who | Effect |
|---|---|---|
| `POST /api/v1/collab/projects` | human, tenant `owner` on body.tenant | create project, owner = caller |
| `GET /api/v1/collab/projects` | any human | projects the caller owns or is an active member of |
| `GET /api/v1/collab/projects/{id}` | owner or member | project; others 404 |
| `PATCH /api/v1/collab/projects/{id}` | owner | title, raise classification, archive (revision++) |
| `POST /api/v1/collab/projects/{id}/invitations` | owner | create `pending_owner` invitation, returns `decide_url` |
| `GET /api/v1/collab/invitations` | any human | invitations where caller is inviter or recipient |
| `DELETE /api/v1/collab/invitations/{id}` | inviter | revoke (no page) |
| `POST /api/v1/collab/invitations/{id}/decline` | recipient | decline |
| `DELETE /api/v1/collab/projects/{id}/members/{prn}` | owner, or the member itself (leave) | remove + revoke member grants, revision++ |
| `POST /api/v1/collab/projects/{id}/grants` | owner | create `pending_owner` grant, returns `decide_url` |
| `GET /api/v1/collab/grants` | any human | grants where caller is owner or grantee |
| `DELETE /api/v1/collab/grants/{id}` | owner; platform admin break-glass | revoke, revision++ |
| `GET /api/v1/collab/projects/{id}/access?operation=` | owner or member | own access decision + revision |

Caller checks, in a shared helper `collabCaller(w, r)`:
- resolved human principal (`user.Identity()`, kind human, `user.PrincipalID()` valid);
- not agent, not relayed/delegated (`actingPrincipal` empty) for writes;
- token audience equals the default access audience (`OAuthServer.accessAudience()`, the value
  `ResolveResource` mints for `/mcp`); tokens minted for support or Glovo resources are refused. Task 1
  confirms where the verified audience is exposed on `auth.User` and adds an accessor if needed.
- Collaboration never touches `User.Groups`, `PrincipalAuthz` or tenant roles of the collaborator: a
  member gains no tenant visibility, no WorkItem visibility, nothing outside `/api/v1/collab/*`.

### 3. Trusted decide pages (`internal/api/collab_decide_page.go`)

Copy the mechanics of `deploy_approval_page.go` (own callback path, `__Host-` cookie, flow kinds,
one-time CSRF, fresh ZITADEL sign-in, `UserForSignIn`), mounted only when `COLLAB_UI_ENABLED=true` and the
page options are complete:

- `GET /collab/invitations/{cinv_id}`: shows project title, project id, owner tenant, recipient principal
  and display name, expiry. Signed-in inviter: confirm (`pending_owner -> pending_recipient`). Signed-in
  recipient: accept or decline (`pending_recipient -> accepted` + membership). Anyone else: refusal, audit
  `denied`, no state change.
- `GET /collab/grants/{cgr_id}`: shows project, grantee, operation, expiry, daily quota, classification
  ceiling and the current authority revision; only the signed-in project owner can confirm. The confirm
  POST binds the digest of the shown fields (same as `approval_binding.go`), so a grant changed between
  render and confirm is refused.

The invitation link contains no secret: possession of the URL grants nothing because the decision is
bound to who signs in. Single use comes from the CAS on `state`.

### 4. MCP tools (`internal/mcp/collab.go`)

Thin wrappers forwarding the caller's token, like `workitems.go`:
- read-only: `mctl_list_collab_projects`, `mctl_get_collab_project`, `mctl_list_collab_invitations`,
  `mctl_list_collab_grants`, `mctl_check_collab_access`;
- request-only (create pending records, return `decide_url`, state that the person must open it and that
  the tool cannot decide): `mctl_create_collab_project`, `mctl_request_collab_invitation`,
  `mctl_request_collab_grant`;
- de-escalation: `mctl_revoke_collab_grant`, `mctl_leave_collab_project` (destructive hint true).
Ten tools; `TestNewMCPServer_ToolCount` and annotation hints are updated. None are added to
`docs/portal-allowlist.json`. `mctl_whoami` already shows the caller's principal id, which is how the
recipient tells the inviter who they are.

Tool/scope matrix (also published in `docs/collaboration.md`): every tool requires the `mctl` scope and the
default audience; no agent run scope (`agent_scope.go`) admits them; reads are limited to the caller's
own records; no tool reaches `/collab/*` page routes or a confirm/accept endpoint (asserted by test, as
#868 T9 does for execution routes).

### 5. Wiring and docs

- `cmd/api/main.go`: read `COLLAB_ENABLED`, `COLLAB_UI_ENABLED`, page ZITADEL client env (mirroring the
  deploy approval page vars); construct `collab.Store` on the shared pool; pass `Collab` options to the
  router. `helm/values.yaml`: both flags `"false"`; golden file updated.
- `docs/collaboration.md`: model, state machines, tool/scope matrix, connection instructions for Claude
  Code (`claude mcp add --transport http mctl <base>/mcp`) and Codex (remote MCP server entry with the same
  URL), and the onboarding step list with planning targets (<=6 steps, <=15 minutes; not measured).
- `docs/openapi` spec entries for the new routes (`internal/openapi`).

## Alternatives

1. Add collaborators as GitOps tenant members with role `viewer`. Rejected: grants tenant-wide reads
   (services, logs, work items), which the issue explicitly forbids, and requires a gitops PR per invite.
2. Reuse `aar_` action approvals for invitations and grants. Rejected: their deciders are human platform
   admins (#571), they authorize one side effect of one execution, and they have no membership or revision
   concept; bending them would change an established contract.
3. A new OAuth scope or a separate MCP resource (`collab.mctl.ai`) per project. Rejected: the issue asks
   for no broad scope and one MCP URL; scopes cannot express per-project grants, and a new resource would
   need the deferred gateway work.
4. Decide invitations through bearer REST calls (owner token). Rejected: an agent holding the owner's MCP
   token could invite or grant on the owner's behalf; only a fresh interactive sign-in distinguishes the
   person (rationale recorded in `deploy_approval_page.go`).

## Platform impact

- Migrations: five new tables created idempotently at start-up; no change to existing tables. Additive and
  backward compatible. Rollback leaves unused tables.
- Default dark: with flags off, routes answer 503, pages are unmounted, tools answer the 503 as a tool
  error. Tool list grows by ten for every MCP client (description text states the feature may be
  unavailable).
- Resource impact: negligible (small tables, per-project row lock, one extra role read on access checks).
- Risks and mitigations:
  - Privilege leak into tenant data: collaboration code never writes `User.Groups`; negative tests assert a
    member gets 404/403 on tenant, service and WorkItem routes of the owner's tenant.
  - Agent self-authorization: decisions only on fresh-sign-in pages; test asserts no MCP tool reaches a
    decide route and bearer confirm routes do not exist.
  - Stale authority in M2: `authority_revision` increments on every reduction; `Access` is the only check.
  - Owner loses tenant ownership: access check re-reads the owner's role; failure to read is 503.
  - Concurrency: per-project `FOR UPDATE` plus CAS; race tests run with `-race` against Postgres.
  - Unobserved deployed config: enabling requires a separate release decision and verifying the ZITADEL
    client and `TENANT_AUTHZ_MODE=principal` in production first (collab refuses to serve unless principal
    mode is on).
