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
- Audience admission today (re-read at the pinned SHA): `oauth_server.go` JWT verification (around lines
  2544-2567) switches over the audience: a downstream resource is refused even when mixed with the API
  audience, the Glovo resource must be an exact singleton (`len(Audience) != 1` refuses), the support resource
  wins over an API entry, otherwise an audience that merely CONTAINS `accessAudience()` is accepted. An unknown
  audience is `aud_mismatch`. Adding a value to `ResolveResource` alone therefore does not make a Connect token
  verifiable, and the default-audience branch must never accept a Connect audience mixed into an array.
- Route gates and host routing precedents (`router.go`, authenticated group around lines 729-745 and the end of
  the router): `glovoAudienceGate` and `supportAudienceGate` run first so a restricted-audience token reaches
  only its own routes; `withGlovoBasketHost` wraps the router for a dedicated host. Both are the model for a
  Connect gate and host wrapper; Host is never the authority.
- Protected-resource metadata (`oauth_handlers.go` around lines 117-150): the root document and the
  `/mcp`-suffixed alias describe different resources, both with `authorization_servers = BaseURL`, and the
  `WWW-Authenticate` resource_metadata hint follows the same path split. JWT `iss` must equal `BaseURL`.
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
  `authority_revision BIGINT NOT NULL DEFAULT 1`,
  `created_at`, `archived_at`.
- `collab_invitations`: `id` (`cinv_`), `project_id`, `inviter_principal`, `recipient_principal`,
  `state` (`pending_owner|pending_recipient|accepted|declined|revoked`), `expires_at`, `decided_at`,
  `accepted_at`, `idempotency_key`, `UNIQUE (inviter_principal, idempotency_key)`. Expiry is lazy (derived
  at read and in every CAS predicate), like action approvals.
- `collab_memberships`: `(project_id, principal_id)` primary key, `state` (`active|removed`),
  `invitation_id`, `created_at`, `removed_at`. Role is implicit `collaborator`; there is no column that
  could hold `owner` or `admin`.
- `collab_grants`: `id` (`cgr_`), `project_id`, `grantee_principal`, `operation`, `state`
  (`pending_owner|active|revoked`), `expires_at`,
  `granted_by`, `activated_revision`, `idempotency_key`, timestamps.
- `collab_events`: append-only (`project_id`, `seq`, `kind`, `actor_principal`, `owner_principal`,
  `recipient_principal`, `revision_after`, `detail JSONB`, `created_at`).

Every mutation runs in one transaction that first takes `SELECT ... FROM collab_projects WHERE id=$1 FOR
UPDATE`, applies a compare-and-set on the child row (state + expiry + bound principals in the `WHERE`),
increments `authority_revision` when authority shrinks or changes, and appends a `collab_events` row. This serializes concurrent changes per project and makes the revision strictly monotonic.

Fixed limits are enforced under a lock, never by a read-then-write: project creation first takes
`pg_advisory_xact_lock(hashtextextended('collab_owner:' || owner_principal, 0))` (no project row exists yet to
`FOR UPDATE`), counts the owner's non-archived projects, then inserts, so two concurrent creates at cap-1 cannot
both succeed. The caps have separate counters: at invitation creation, under the project row lock, count unexpired `pending_owner` plus `pending_recipient` invitations (max 20; rows with `expires_at <= now` are excluded, so lazy expiry never exhausts the cap); pending invitations do not consume active-member slots. At acceptance, under the same project row lock, check that active memberships are fewer than 10 before moving the invitation to `accepted` and inserting the membership in the same transaction; two concurrent accepts at 9 active members cannot both succeed, and a capacity refusal leaves the invitation pending. "One active grant per (project, grantee, operation)" is a partial unique index `WHERE state IN ('pending_owner','active')`; because expiry is lazy, grant creation first retires any expired row of that tuple under the same project lock (state `revoked`, event kind `expired_retired`, no revision change) so an expired record never blocks renewal. A pending record (invitation or grant) grants nothing; an unexpired pending invitation counts only toward the pending-invitation cap and a pending grant only toward the per-tuple uniqueness; actual human consent is only the decide-page transition.

Domain function `Access(ctx, projectID, callerPrincipal, operation, now) (Decision, error)` returns
`{allowed, reason, authority_revision, grant_id, expires_at}`. It is the single fence M2/M3 call before a data read AND again at release time as a full evaluation (grant state and expiry, membership, owner tenant role, archive), not merely a comparison of the revision number; the revision is evidence for audit and caching, not a substitute. An unreadable store or an unreadable owner
tenant role returns an error, which callers map to 503, never to allow.

`allowedOperations = {"agent.context.query"}` is a constant set.

### 2. REST routes (`internal/api/handlers_collab.go`), mounted in the authenticated group

Served only as the section 6 routing table says: on the Connect host when Connect is ready; 503 `connect_unavailable` when it is not ready; 404 on every other host. There is no separate `collab_unavailable` contract.

| Route | Who | Effect |
|---|---|---|
| `POST /api/v1/collab/projects` | human, tenant `owner` on body.tenant | create project, owner = caller |
| `GET /api/v1/collab/projects` | any human | projects the caller owns or is an active member of |
| `GET /api/v1/collab/projects/{id}` | owner or member | project; others 404 |
| `PATCH /api/v1/collab/projects/{id}` | owner | title, archive (revision++) |
| `POST /api/v1/collab/projects/{id}/invitations` | owner | create `pending_owner` invitation, returns `decide_url` |
| `GET /api/v1/collab/invitations` | any human | invitations where caller is inviter or recipient |
| `DELETE /api/v1/collab/invitations/{id}` | inviter | revoke (no page) |
| `POST /api/v1/collab/invitations/{id}/decline` | recipient | decline |
| `DELETE /api/v1/collab/projects/{id}/members/{prn}` | owner, or the member itself (leave) | remove + revoke member grants, revision++ |
| `POST /api/v1/collab/projects/{id}/grants` | owner | create `pending_owner` grant, returns `decide_url` |
| `GET /api/v1/collab/grants` | any human | grants where caller is owner or grantee |
| `DELETE /api/v1/collab/grants/{id}` | owner; platform admin break-glass | revoke, revision++ |
| `GET /api/v1/collab/projects/{id}/access?operation=` | owner or member | own access decision + revision |
| `GET /api/v1/collab/identity` | any human (Connect audience) | the caller's own principal id and display name only; backs `mctl_get_collab_identity` (the main `whoami` route refuses Connect tokens) |

Caller checks, in a shared helper `collabCaller(w, r)`:
- resolved human principal (`user.Identity()`, kind human, `user.PrincipalID()` valid);
- not agent, not relayed/delegated (`actingPrincipal` empty) for writes;
- token audience equals the Connect resource audience (a new value resolved by `ResolveResource` for `https://connect.mctl.ai/mcp`); tokens minted for the default API audience, support or Glovo are refused. Task 1 confirms where the verified audience is exposed on `auth.User` and adds an accessor if needed.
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
- `GET /collab/grants/{cgr_id}`: shows project, grantee, operation, expiry and the current authority revision; only the signed-in project owner can confirm. The confirm
  POST binds the digest of the shown fields (same as `approval_binding.go`), so a grant changed between
  render and confirm is refused.

The invitation link contains no secret: possession of the URL grants nothing because the decision is
bound to who signs in. Single use comes from the CAS on `state`.

### 4. MCP tools (`internal/mcp/collab.go`)

Thin wrappers forwarding the caller's token, like `workitems.go`:
- read-only: `mctl_list_collab_projects`, `mctl_get_collab_project`, `mctl_list_collab_invitations`,
  `mctl_list_collab_grants`, `mctl_check_collab_access`, `mctl_get_collab_identity` (returns only the caller's own principal id and display name, so a recipient can tell the inviter who they are; the main registry's `mctl_whoami` is not on the Connect endpoint);
- request-only (create pending records, return `decide_url`, state that the person must open it and that
  the tool cannot decide): `mctl_create_collab_project`, `mctl_request_collab_invitation`,
  `mctl_request_collab_grant`;
- de-escalation: `mctl_revoke_collab_grant`, `mctl_leave_collab_project` (destructive hint true).
Eleven tools, registered ONLY in the isolated Connect registry (section 6); the main registry and its `TestNewMCPServer_ToolCount` are unchanged, and a new test pins the Connect registry's exact tool list. None are added to `docs/portal-allowlist.json`. 

Tool/scope matrix (also published in `docs/collaboration.md`): every tool requires the `mctl` scope and an exact singleton Connect audience; no agent run scope (`agent_scope.go`) admits them; reads are limited to the caller's
own records; no tool reaches `/collab/*` page routes or a confirm/accept endpoint (asserted by test, as
#868 T9 does for execution routes).

### 5. Wiring and docs

- `cmd/api/main.go`: read `COLLAB_ENABLED`, `COLLAB_UI_ENABLED`, page ZITADEL client env (mirroring the
  deploy approval page vars); construct `collab.Store` on the shared pool; pass `Collab` options to the
  router. `helm/values.yaml`: both flags `"false"`; golden file updated.
- `docs/collaboration.md`: model, state machines, tool/scope matrix, connection instructions for Claude Code (`claude mcp add --transport http mctl-connect https://connect.mctl.ai/mcp`) and Codex (remote MCP server entry with the same URL), and the onboarding step list with planning targets (<=6 steps, <=15 minutes; not measured).
- `docs/openapi` spec entries for the new routes (`internal/openapi`).


### 6. Dedicated Connect endpoint and isolated registry (owner decision 2026-12-02)

Smallest safe topology: a dedicated route and an isolated tool registry inside the existing mctl-api process,
reusing its identity, policy and persistence. A thin separately deployed Connect service is NOT proposed for
the MVP: it would add a deployment, a credential path and a second authorization stack for no MVP benefit, and
it can be split out later because the user-facing URL stays `https://connect.mctl.ai/mcp`.

- Second MCP server instance (`internal/mcp`, built by a new constructor next to `NewMCPServer`) that registers only the eleven collaboration tools. Requests whose Host is the reserved constant `connect.mctl.ai` are served by this instance at `/mcp` when Connect is ready and answered 503 `connect_unavailable` when it is not; all other hosts keep the main registry and are never given Connect tools. The Host header only picks the registry and metadata. Every tool call still verifies the token audience and the stored grant.
- `internal/auth/oauth_resource.go` `ResolveResource`: add one resource value for the Connect URL with its own
  audience constant. No new scope, no new issuer; the existing authorization server mints the token.
- Discovery: see the contract below; there is one issuer (`BaseURL`) and no authorization-server metadata on the Connect host. Task 2b checks what else the public URL needs so Claude Code and Codex discover the right resource.
- Both-direction confusion guards: the main API middleware refuses a Connect-audience token everywhere; the
  collaboration routes and the Connect registry refuse any other audience (including an admin-capable
  default-audience token). Neither depends on the Host header.
- Trusted decide pages (`/collab/...`) and their OAuth callback path follow the routing table below (served only by `withConnectHost`, only on the Connect host, only when Connect is ready and the UI flag is on), with the existing fresh-sign-in mechanics.

Audience admission and discovery contract (every item has a real-HTTP test, not only a synthetic registry):
- Verifier: add a Connect branch to the audience switch in `oauth_server.go` that requires the Connect resource to
  be the EXACT singleton audience, first in the switch, so `[connect, default]`, `[connect, support]`,
  `[connect, glovo]`, a missing audience and an empty audience are all refused; the default-audience branch
  refuses any array containing the Connect audience. The verified identity (principal, caller kind, audience)
  is preserved through the provider and auth middleware to `auth.User`.
- Gate: a `connectAudienceGate` modeled on `glovoAudienceGate` runs first in the authenticated group and lets a
  Connect-audience token reach only the Connect MCP endpoint and `/api/v1/collab/*` (including the internal
  loopback request a tool makes to the REST route with the caller's own token). Every other authenticated
  route, tool and metadata-bearing endpoint denies it irrespective of Host. The reverse gate: collab routes and
  the Connect registry refuse any non-Connect audience.
- Host wrapper: a `withConnectHost` modeled on `withGlovoBasketHost` implements the routing table below. It selects what is served; it never authorizes.
- Normative routing and readiness table (the single source for host, readiness and page behaviour; requirements
  and tasks refer to it and do not restate it). Host is normalized first: case-insensitive; an explicit `:443` is
  stripped; any other port, or a malformed value, on the reserved hostname `connect.mctl.ai` answers 400
  `connect_host_invalid` and is never routed to the main router. The constant is matched independently of any
  setting; startup refuses a build where it equals the main API host or the Glovo basket host.

  | Host | Connect state | MCP, protected-resource metadata, collab REST | Decide pages and callback (`/collab/...`) |
  |---|---|---|---|
  | `connect.mctl.ai` | not ready (`COLLAB_ENABLED` not `true` or `TENANT_AUTHZ_MODE` not `principal`) | 503 `connect_unavailable` | 503 `connect_unavailable` |
  | `connect.mctl.ai` | ready, `COLLAB_UI_ENABLED` not `true` or page options incomplete | served | 404 |
  | `connect.mctl.ai` | ready, UI enabled | served | served (interactive trusted sign-in and consent only) |
    | `connect.mctl.ai` | ready | every other path (main API routes, main MCP registry) answers 404 | 404 unless listed above |
  | any other host | any | Connect registry never served; collab REST 404; Connect metadata 404 | 404 |

  An unknown host gains no authority. Absolute `decide_url` values are built from the canonical Connect base
  constant, never from the inbound Host or `X-Forwarded-*`. The `__Host-` cookie and the ZITADEL callback bind to
  the Connect host. No bearer route confirms an invitation or grant.
- Tool to REST loopback: the Connect-registry tool wrappers call the existing fixed internal HTTP destination used
  by the other tool wrappers (task 1 confirms which), set `request.Host` explicitly to the reserved Connect
  hostname on that Connect-only client, and forward the caller's own Connect bearer. They never resolve public
  DNS, never go through the external ingress, and never trust an inbound Host or forwarded header, so the tools
  work before DNS or ingress for `connect.mctl.ai` exist. `connectAudienceGate` still admits only a singleton
  Connect audience on `/api/v1/collab/*`.
- Discovery: on the Connect host, an unauthenticated request to `/mcp` answers 401 with
  `WWW-Authenticate: Bearer resource_metadata="https://connect.mctl.ai/.well-known/oauth-protected-resource/mcp"`
  (not a bare 403). That document has `resource = https://connect.mctl.ai/mcp` and `authorization_servers` = the canonical issuer `BaseURL`; the authorization server and JWT `iss` stay on the existing issuer and no authorization-server metadata is served on the Connect host. The root `/.well-known/oauth-protected-resource` on the Connect host is an alias that advertises the identical resource `https://connect.mctl.ai/mcp` (no separate protected root resource), and `ResolveResource` accepts exactly that value. On the main host, root and alias metadata stay consistent with the resource each describes, and the existing API, support and Glovo discovery documents are byte-for-byte unchanged.
- Token lifecycle: authorization-code exchange and refresh preserve the requested resource and refuse a mismatch
  (a Connect refresh token cannot mint a default-audience token and the reverse). When Connect is disabled the
  Connect resource is refused at mint and at refresh with `invalid_target`.
- Dark states: when Connect is not ready, the table's first row applies, the Connect resource is refused at mint and refresh with `invalid_target`, and one startup log line states why. There is no `CONNECT_PUBLIC_HOST` setting; the host is a code constant.
- Rollout dependency, not part of this proposal's authorization: DNS record, TLS certificate, ingress host and
  any mctl-gitops values for `connect.mctl.ai` need their own reviewed PR and owner gate; mctl-gitops is
  public, so the hostname is fine there but no principal ids or customer names go in.

## Alternatives


1. Add collaborators as GitOps tenant members with role `viewer`. Rejected: grants tenant-wide reads
   (services, logs, work items), which the issue explicitly forbids, and requires a gitops PR per invite.
2. Reuse `aar_` action approvals for invitations and grants. Rejected: their deciders are human platform
   admins (#571), they authorize one side effect of one execution, and they have no membership or revision
   concept; bending them would change an established contract.
3. A new OAuth scope, or one MCP resource per project. Rejected: scopes cannot express per-project grants and per-project resources would need the deferred gateway work. A single product resource and audience for Connect (section 6) is adopted instead, by owner decision, because it keeps the admin-capable `api.mctl.ai/mcp` token out of the product endpoint.
3b. A separately deployed Connect service with its own persistence or issuer. Rejected for the MVP (see section 6); reconsider when an independent release cadence is needed.
4. Decide invitations through bearer REST calls (owner token). Rejected: an agent holding the owner's MCP
   token could invite or grant on the owner's behalf; only a fresh interactive sign-in distinguishes the
   person (rationale recorded in `deploy_approval_page.go`).

## Platform impact

- Migrations: five new tables created idempotently at start-up; no change to existing tables and no placeholder columns for quotas or classification. Additive and backward compatible. Rollback leaves unused tables.
- Default dark: with flags off, the Connect host answers 503 `connect_unavailable` for the whole Connect surface, other hosts answer 404 for collab routes and pages, and there is no fallback to the main registry. The main MCP tool list does not grow: collaboration tools live only on the Connect endpoint.
- Resource impact: negligible (small tables, per-project row lock, one extra role read on access checks); the second registry is in-process.
    - Pilot prerequisite (owner role): creating a project needs tenant role `owner` on an existing GitOps tenant and keeps needing it for access checks. Whether both intended pilot users already hold that without admin escalation or tenant-wide sharing is NOT verified here; if not, it is an onboarding prerequisite reported before pilot GO, and this proposal changes neither tenant membership nor the owner check.
- Token/resource confusion: an admin-capable default-audience token must not work on Connect and a Connect token must not work on the main API; both directions are tested (T11, T14) and mutation-checked (T13).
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
