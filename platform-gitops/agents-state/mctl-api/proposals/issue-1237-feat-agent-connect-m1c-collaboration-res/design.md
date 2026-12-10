# Design: issue-1237-feat-agent-connect-m1c-collaboration-res

## Current state

Audited at mctl-api `ec91c2f` (merge of PR #1244, M1b). M1a is merged and includes follow-up #1243.

Parent specification: mctl-gitops `platform-gitops/agents-state/mctl-api/proposals/issue-1230-feat-agent-connect-m1-native-mcp-onboard/`.
This run recomputed its digest with `scripts/proposal-content-digest.py`, and the result equals the
pinned `sha256:055d1195...48fb`. This slice implements parent design section 2 and the REST rows of
section 6, and parent task 4.

M1a store (`internal/collab`)
- `store.go`: `NewStore(ctx, connStr, opts...)`, `WithOwnerRoleReader`. Every mutation runs in
  `withProjectTx` (project row `FOR UPDATE`) or `withOwnerTx` (advisory lock). The store trusts the
  principal and tenant arguments it is given (`doc.go`, "Slice boundary").
- Entry points: `CreateProject(owner, tenant, title)` (no idempotency key), `RenameProject`,
  `ArchiveProject` (returns `Project` with the bumped revision), `ListProjectsFor`, `GetProjectFor`
  (returns `ErrNotFound` to non-owner and non-member callers), `RequestInvitation(projectID, inviter,
  recipient, expiresAt, key)`, `ConfirmInvitation`, `AcceptInvitation`, `DeclineInvitation(id, signer)`,
  `RevokeInvitation(id, actor)` (returns revision), `ListInvitationsFor`, `RemoveMember(projectID, member,
  actor)` (returns revision), `RequestGrant(projectID, actor, grantee, op, expiresAt, key)`,
  `ConfirmGrant`, `RevokeGrant(id, actor, adminBreakGlass)` (returns revision), `ListGrantsFor`,
  `Access(ctx, projectID, caller, op, now)`.
- `errors.go`: 18 typed errors: `ErrInvalid`, `ErrNotFound`, `ErrNotOwner`, `ErrWrongSigner`,
  `ErrStateConflict`, `ErrExpired`, `ErrArchived`, `ErrSelfInvitation`, `ErrSelfGrant`,
  `ErrAlreadyMember`, `ErrNotMember`, `ErrOperationNotAllowed`, `ErrGrantExists`,
  `ErrIdempotencyConflict`, `ErrLimitProjects`, `ErrLimitPendingInvitations`, `ErrLimitMembers`,
  `ErrOwnerRoleUnavailable`. Any other error is an infrastructure failure.
- Observed refusal order: idempotent replay comes first, so a replay by the same actor and key returns
  the stored record. Then `ErrNotOwner`, then `ErrArchived`, then the self, member and expiry checks.
  `refuseInvitation` reports `ErrWrongSigner` before the state, and `archivedRefusal` tells
  `ErrArchived` only to the bound signer. `RevokeGrant` returns `ErrNotOwner` unless the actor is the
  owner or `adminBreakGlass` is set. `RemoveMember` returns `ErrNotOwner` unless the actor is the owner
  or the member, and then `ErrNotMember`. It also revokes that member's pending invitations without a
  separate event (`memberships.go`, debt item in #1242).
- `access.go`: `Access` answers `ReasonProjectNotFound` to non-owner and non-member callers, and
  `ReasonNotMember` to the owner. Owner standing is read with no admin pass, and a read failure wraps
  `ErrOwnerRoleUnavailable`.
- `types.go`: `MaxInvitationTTL` 7 days, `MaxGrantTTL` 30 days, fixed limits, `OperationQuery`. Expiry
  is lazy (`EffectiveState`).

M1b Connect surface (`internal/api/connect_host.go`, `connect_audience_gate.go`, `internal/auth/connect.go`)
- `ConnectRoutes{Ready, UIEnabled, MCP, Collab, Pages}`. `withConnectHost` routes the reserved host
  `auth.ConnectHost` to `connectRouter()`, answers 503 `connect_unavailable` when not ready, and answers
  404 for `isCollabPath` on every other host.
- `connectRouter()` sets up the middleware chain: RequestID, client meta, Recoverer, security headers,
  metrics, then `skipLoopbackRateLimit(httprate.Limit(120, time.Minute, keyByTrustedIP))`. The
  authenticated group runs `connectBearerRequired`, `opts.AuthMiddleware`, `connectHostAudienceGate`
  (403 `collab_audience_refused` unless `u.IsConnectAudience()`) and a 30 s timeout. It mounts
  `c.Collab` at `/api/v1/collab` and `/api/v1/collab/*`, and a nil `Collab` answers 404. A comment in
  the router says the collab routes "carry their own per-user limit", but no such limiter exists yet.
- `connectAudienceGate` refuses Connect tokens on the main router. `auth.ConnectBaseURL` =
  `https://connect.mctl.ai` is exported for M1c and M1d.
- `cmd/api/connect.go` `configureConnect`: `const ready = false` ("M1e derives it"). It returns
  `&api.ConnectRoutes{Ready: false, MCP: mcp}`, so `Collab` is nil in production.
- `connect_host_test.go` `newConnectHarness` builds a real OAuth server, forged tokens for every
  audience mix, and a router with `Connect` set. `TestConnectRouterLoopbackNotCountedByPerIPLimit`
  checks the per-IP limiter.

Identity and authorization helpers
- `internal/auth`: `User.IsConnectAudience()`, `TokenAudience()`, `PrincipalID()`,
  `PrincipalUnresolved()`, `Identity()` (`Kind` human, agent or service), `IsAgent()`,
  `ActingPrincipal()`, `DelegatingAgent()`, `RelaySurface()`, `ViaPrincipalID()`, `IsAdmin()`. The
  connect flag is set only for GitHub and principal identities (`oidc.go` around line 1447), so agent
  and relayed users cannot carry it today.
- `internal/api/tenant_role.go`: `checkTenantRoleByPrincipal` calls `roleGate`, which passes a platform
  admin for every tenant, then `decideWrittenRole` over
  `opts.PrincipalMembership.MemberRolesForPrincipal` (403 `denied` versus 503 `error`). The 403 code
  `tenant_role_forbidden` already exists (`handlers_work_items.go` `wiCodeRoleForbidden`).
- `opts.TenantAuthzMode` / `TenantAuthzPrincipal`: the same principal-mode guard is used in
  `handlers_glovo_admin.go:56` and `glovo_access_self_page.go:332`.
- Global user limiter pattern (`router.go:816`, "Global rate limit"): `httprate.Limit(300, 1m)` keyed
  `"user:" + rateLimitSubject(r, user)`.
- Response and audit helpers: `writeErrorCode(w, status, code, msg, details)` (`handlers_read.go`),
  `writeJSON`. `h.logAudit(r, audit.Entry{...})` (`clientmeta.go`) fills client IP, request id and
  principal id. A per-feature helper example is `auditGlovoAccess` (`glovo_access.go`).
- OpenAPI: `internal/openapi/openapi.yaml`, guarded by `embed_test.go` (parses, no closed `allOf`
  bodies). It has no collab paths today.

Deployed state checked:
- `mctl_get_service_config team=admins service=mctl-api`: error "service not found: admins/mctl-api"
  (mctl-api is not a catalogue service).
- `$MCTL_GITOPS_ROOT/services/*/`: no `mctl-api` directory. No values file in services or tenants
  mentions `COLLAB_ENABLED` or `connect.mctl.ai`.
- Result: deployed `TENANT_AUTHZ_MODE` and flags were not observed. This is a gap, not an absence. The
  slice does not depend on them because the Connect host stays 503 (`Ready` is a code constant
  `false`) and `Collab` stays nil in production.

## Proposed solution

### 1. Store seam and mounting

- `internal/api/interfaces.go`: add `CollabStore`, an interface with exactly the M1a methods this slice
  calls (all entry points except `ConfirmInvitation`, `AcceptInvitation` and `ConfirmGrant`, which
  belong to the pages). `*collab.Store` satisfies it. Handler tests use a recording fake. The
  Postgres-backed tests use the real store.
- `Options.CollabStore CollabStore` (nil by default). In `NewRouter`, when `opts.Connect != nil &&
  opts.Connect.Collab == nil && opts.CollabStore != nil`, set
  `opts.Connect.Collab = h.collabRoutes(opts.CollabStore)` before `withConnectHost` is built. This is
  the frozen mount path, `ConnectRoutes.Collab`. Nothing is added to the main chi tree, and a
  `chi.Walk` test asserts that no main route starts with `/api/v1/collab`.
- `collabRoutes` returns a `chi.Router` whose first middleware is the per-user limiter (section 4). The
  routes follow, relative to `/api/v1/collab` and mounted with `chi.Mount` semantics so both
  `/api/v1/collab` and `/api/v1/collab/*` resolve.
- `cmd/api` is not changed. `configureConnect` keeps `Ready=false` and no store (M1e).

### 2. `collabCaller` and its pure core

```go
type collabCallerView interface { // *auth.User satisfies it
    IsConnectAudience() bool; TokenAudience() ([]string, bool)
    Identity() (auth.Identity, bool); PrincipalID() string; PrincipalUnresolved() bool
    IsAgent() bool; ActingPrincipal() string; DelegatingAgent() (string, bool)
    RelaySurface() (string, bool); ViaPrincipalID() string; IsAdmin() bool
}
func decideCollabCaller(u collabCallerView, mode TenantAuthzMode, write bool) (status int, code string)
func (h *Handlers) collabCaller(w http.ResponseWriter, r *http.Request, op string, write bool) (*auth.User, string, bool)
```

The checks run in this order, and each has its own named test (parent T13):
1. `mode != TenantAuthzPrincipal`: 503 `connect_unavailable`. This is the parent's only dark
   contract; no second one is introduced.
2. A nil user, `!IsConnectAudience()`, or `TokenAudience()` not exactly `[auth.ConnectResource]`:
   403 `collab_audience_refused`. This is the exact-singleton check, repeated from M1b.
3. `Identity()` not ok or `Kind != KindHuman`, or `IsAgent()`: 403 `collab_caller_refused`.
4. `PrincipalUnresolved()` or `PrincipalID() == ""`: 503 `collab_principal_unavailable`.
5. For a write, `ActingPrincipal() != ""`, `DelegatingAgent()` set, `RelaySurface()` set or
   `ViaPrincipalID() != ""`: 403 `collab_caller_refused`.

On refusal, `collabCaller` writes the response through `writeErrorCode` and calls `auditCollab` with
status `denied` (or `error` for 503). The pure function lets tests pass a fake view, for example a
Connect-audience agent or relayed caller, which `auth` constructors cannot build today. No `auth`
change is needed.

### 3. Routes and behaviour

| Route | Caller rule (after `collabCaller`) | Store call | Success |
|---|---|---|---|
| `POST /projects` `{tenant,title}` | role `owner` on tenant, no admin pass | `CreateProject(prn, tenant, title)` | 201 project |
| `GET /projects` | any | `ListProjectsFor(prn)` | 200 `{projects}` |
| `GET /projects/{id}` | owner or member | `GetProjectFor` | 200 project |
| `PATCH /projects/{id}` `{title}` or `{archived:true}` | owner (pre-read) | `RenameProject` / `ArchiveProject` | 200 project |
| `POST /projects/{id}/invitations` | owner (pre-read) | `RequestInvitation` | 201/200 invitation + `decide_url` |
| `GET /invitations` | any | `ListInvitationsFor(prn)` | 200 `{invitations}` |
| `DELETE /invitations/{id}` | inviter (pre-read from own list) | `RevokeInvitation` | 200 invitation + `authority_revision` |
| `POST /invitations/{id}/decline` | bound recipient (store) | `DeclineInvitation` | 200 invitation |
| `DELETE /projects/{id}/members/{prn}` | owner, or `{prn}` == caller (pre-read) | `RemoveMember` | 200 `{authority_revision}` |
| `POST /projects/{id}/grants` | owner (pre-read) | `RequestGrant` | 201/200 grant + `decide_url` |
| `GET /grants` | any | `ListGrantsFor(prn)` | 200 `{grants}` |
| `DELETE /grants/{id}` | owner (pre-read from own list) or `IsAdmin()` break-glass | `RevokeGrant(id, prn, admin)` | 200 grant + `authority_revision` |
| `GET /projects/{id}/access?operation=` | any (store decides) | `Access(id, prn, op, now)` | 200 decision |
| `GET /identity` | any | none | 200 `{principal_id, display_name}` |

- Pre-read: project-scoped routes first call `GetProjectFor(id, prn)`. `ErrNotFound` gives 404
  `collab_project_not_found`, which also covers owner and tenant fields in the body or query that
  differ from the stored project. For an owner-only route, a visible project whose owner is not the
  caller gives 403 `collab_not_owner` before any store write. The store re-checks inside its lock, so
  the pre-read is defence in depth and never the authority. Invitation and grant revoke look the record
  up in the caller's own `ListInvitationsFor` / `ListGrantsFor`. A record that is not there gives 404,
  except for the admin break-glass on grants, which goes straight to the store with
  `adminBreakGlass=true`.
- Decline does no pre-read, so `ErrArchived` reaches only the bound signer, as the store decides.
- Admin: `IsAdmin()` is used only to set `adminBreakGlass` on `DELETE /grants/{id}`, and only when the
  caller passed the write check (never relayed or delegated). Project creation reads the role through
  `decideWrittenRole` over `PrincipalMembership.MemberRolesForPrincipal` without `roleGate`, so an admin
  gets no pass (see Open questions in requirements.md). A nil `PrincipalMembership` gives 503
  `collab_role_unavailable`.
- Bodies are decoded with a size limit (64 KiB). `expires_at` is RFC 3339 and required, because an
  absolute value keeps idempotent replays byte-identical (the store compares `ExpiresAt.Equal`).
  `idempotency_key` is required on invitation and grant requests. Views use snake_case fields and never
  include idempotency keys.
- `decide_url` is `auth.ConnectBaseURL + "/collab/invitations/" + id` or `.../collab/grants/" + id`.
  It is built only from the constant. Until M1d mounts `Pages`, the link answers 404, which is
  expected.
- The access route maps reasons as follows: `project_not_found` gives 404 `collab_project_not_found`.
  Every other reason gives 200 with `allowed:false`, `reason` and `authority_revision`. An error
  wrapping `ErrOwnerRoleUnavailable` gives 503 `collab_role_unavailable`, and any other error gives 503
  `collab_store_unavailable`.

Store error mapping (`collabStoreError(w, err, route)`, one table, one test row per error):

| Error | Status | Code |
|---|---|---|
| `ErrInvalid` | 400 | `collab_invalid` |
| `ErrNotFound` | 404 | `collab_project_not_found` / `collab_invitation_not_found` / `collab_grant_not_found` (by route resource) |
| `ErrNotOwner` | 403 | `collab_not_owner` |
| `ErrWrongSigner` | 403 | `collab_wrong_recipient` (decline) / `collab_not_owner` (invitation revoke) |
| `ErrStateConflict` | 409 | `collab_state_conflict` |
| `ErrExpired` | 409 | `collab_expired` |
| `ErrArchived` | 409 | `collab_project_archived` |
| `ErrSelfInvitation` | 422 | `collab_self_invitation` |
| `ErrSelfGrant` | 422 | `collab_self_grant` |
| `ErrAlreadyMember` | 409 | `collab_already_member` |
| `ErrNotMember` | 409 | `collab_not_member` |
| `ErrOperationNotAllowed` | 422 | `collab_operation_not_allowed` |
| `ErrGrantExists` | 409 | `collab_grant_exists` |
| `ErrIdempotencyConflict` | 409 | `collab_idempotency_conflict` |
| `ErrLimitProjects` | 409 | `collab_limit_projects` |
| `ErrLimitPendingInvitations` | 409 | `collab_limit_pending_invitations` |
| `ErrLimitMembers` | 409 | `collab_limit_members` (reachable only at accept, M1d; mapped and unit-tested here) |
| `ErrOwnerRoleUnavailable` | 503 | `collab_role_unavailable` |
| any other | 503 | `collab_store_unavailable` (text logged, never returned) |

A table test iterates over every exported `Err*` var in `internal/collab/errors.go`, read through
`go/parser`, so a new store error without a mapping fails the build of the test.

### 4. Per-user rate limit

The first middleware of `collabRoutes` is
`httprate.Limit(collabPerUserLimit /*120*/, time.Minute, WithKeyFuncs(func(r) { "collab:" + rateLimitSubject(r, user) }))`.
It is not wrapped in `skipLoopbackRateLimit`, so loopback tool calls count against the calling user.
The Connect router's per-IP limiter already skips loopback (M1b), so no shared per-IP bucket exists
for loopback traffic. A user without a principal never reaches this point, because the auth middleware
and the gate run first in the authenticated group. A 429 response carries code `collab_rate_limited`.

### 5. Audit helper

`func (h *Handlers) auditCollab(r *http.Request, user *auth.User, op, status string, f collabAuditFields)`.
`collabAuditFields` holds the project id, owner principal, recipient principal (or grantee),
invitation id or grant id, revision after, revision observed, and refusal code. It writes one
`audit.Entry` with operation `collab.<op>` (for example `collab.invitation.request`), `Parameters`
`caller_principal`, `owner_principal`, `recipient_principal`, `project_id`, `authority_revision` (only
when returned by the store) or `authority_revision_observed`, and `RefusalCode`. Statuses are
`succeeded`, `denied` and `error`. `RiskLevel` is medium for writes and low for reads. Successful reads
are not audited. Refused reads are audited, as the parent asks that refusals be audited. Member
removal adds `pending_invitations_revoked=not_reported` (#1242 debt stays open).

### 6. OpenAPI

Add the 14 paths to `internal/openapi/openapi.yaml` with tag `collab` and the description "served only
on connect.mctl.ai when Connect is ready; any other host answers 404". Include request schemas
(`CollabProjectCreate`, `CollabProjectPatch`, `CollabInvitationRequest`, `CollabGrantRequest`, none
using closed `allOf`), response schemas, and every status code and error code from section 3. A test
in `internal/api` compares the routes of `collabRoutes` (via `chi.Walk`) with the OpenAPI paths under
`/api/v1/collab`.

## Alternatives

1. Register the routes on the main router behind a host check. Rejected: the frozen contract says
   nothing is mounted on the main router, and the M1b wrapper already answers 404 there.
2. Rely only on the M1b `connectHostAudienceGate` and the store for authorization (no `collabCaller`
   audience check and no handler owner pre-check). Rejected: the issue asks for defence in depth, and
   T13 requires each check to fail its own named test. A store-only owner check cannot be
   mutation-tested at the handler layer.
3. Express expiry as a duration (`expires_in`). Rejected: replaying the same idempotency key a second
   later would compute a different `expires_at` and hit `ErrIdempotencyConflict`, because the store
   compares exact timestamps.
4. Fix the `RemoveMember` audit gap by pre-reading the member's pending invitations. Rejected: a read
   outside the store transaction can disagree with what the store revoked, and the audit entry would
   then claim more than the store reports. A store change belongs to M1a follow-ups.

## Platform impact

- Migrations: none. The M1a tables are already created at start-up by `collab.NewStore`, which
  production does not construct yet.
- Backward compatibility: the main router, the main MCP registry, `TestNewMCPServer_ToolCount`, OAuth
  scopes, discovery and the M1b routing table are unchanged. In production, `Collab` stays nil and the
  Connect host stays 503.
- Resources: one extra indexed read (project pre-read or own-list read) per write. The list read on
  revoke grows with the caller's history. This is acceptable at the fixed limits and is noted for M2.
  One in-memory limiter is added.
- Risks and mitigations:
  - Information leaks through error codes: strangers get 404 from the pre-read, `ErrArchived` only
    comes from the store, and unknown errors return a fixed message. Tests cover each case.
  - Agent self-authorization: no confirm or accept route exists, and a test walks the routes to assert
    this. Agent, relayed and delegated callers are refused on writes by a pure, mutation-tested
    function.
  - Cross-user throttling through loopback: per-principal limiter, with a two-user burst test.
  - Admin escalation: no role pass at creation. Admin is honoured only for grant revoke.
  - Postgres tests skipped silently: the implementer runs them with `TEST_DATABASE_URL` and `-p 1`
    before opening the PR and records the run in the PR (lesson from M1a).
