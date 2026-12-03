# Agent Connect M1c: collaboration REST API (slice of mctl-api#1230)

## Context

mctlhq/mctl-api#1237 is slice M1c of the Agent Connect M1 delivery (#1230, epic mctlhq/.github#453). It
implements parent task 4 only: the collaboration REST API in `internal/api/handlers_collab.go`, with the
shared caller check `collabCaller`, the audit helper `auditCollab`, OpenAPI entries and the behaviour of
the routing table in parent design section 6. It is built on the merged M1a store and `Access` decision
(`internal/collab`, #1235, follow-up #1243) and the merged M1b Connect router, audience gate and host
wrapper (`internal/api/connect_host.go`, #1236). Owner GO (2026-12-03) covers only this slice's
investigation and proposal. The proposal stops at `proposed` and needs its own digest-bound approval.

The parent specification is authoritative: mctl-gitops
`platform-gitops/agents-state/mctl-api/proposals/issue-1230-feat-agent-connect-m1-native-mcp-onboard/`.
Its content digest was recomputed in this run with `scripts/proposal-content-digest.py` and equals the
pinned `sha256:055d11950112d4576cc8462b3968d3ed0b64d8e20b1e1e4b4be16b1063c948fb`. This slice implements:

- parent requirements "Feature gate and surface", "Authentication and caller identity", "Projects", and
  the REST parts of "Invitations", "Grants", "Access check and fence", "Revocation" and "Audit";
- parent design section 2 (route table and `collabCaller`), and the REST rows of the section 6 routing
  table;
- parent tasks.md task 4;
- parent tests T1 (HTTP, up to page-confirmation stubs), T4 (denied audit), T5, T6, T7 (HTTP), T8 (HTTP,
  503 on unreadable role), T10 (REST part), the REST parts of T11 and T12, T15 at API level, and T13 for
  the predicates this slice owns.

M1c does not redesign M1. Where the parent text and the code at the merged SHA disagree, the
disagreement is listed under Open questions and the contract is not changed silently.

## User stories

- AS a project owner (a non-admin human with tenant role `owner`) I WANT to create, rename and archive
  a collaboration project over REST with my Connect token SO THAT the MCP tools (M1e) have one
  authoritative API to call.
- AS a project owner I WANT to request invitations and grants and get a `decide_url` back SO THAT the
  consent itself happens only on the trusted decide page (M1d) and never through a bearer call.
- AS an invited person or collaborator I WANT to list my invitations, projects and grants, decline an
  invitation, leave a project and check my own access SO THAT I can see exactly what I can and cannot do.
- AS a collaborator I WANT `GET /api/v1/collab/identity` to return my own principal id SO THAT I can
  give it to the inviter (the main `whoami` refuses Connect tokens).
- AS a security reviewer I WANT every refusal to be a typed code with a `denied` audit entry, and agent,
  relayed and delegated callers to be refused on every write, SO THAT no agent can act for a person.
- AS the M1e implementer I WANT the REST surface rate-limited per user, including loopback tool calls,
  SO THAT one user's tool traffic cannot throttle another user.

## Acceptance criteria (EARS)

Mounting and surface
- THE SYSTEM SHALL serve the collaboration routes only through the `ConnectRoutes.Collab` slot of the
  Connect router (`internal/api/connect_host.go`), and SHALL register no `/api/v1/collab*` route on the
  main chi router.
- WHILE the Connect host is not ready THE SYSTEM SHALL answer every request with Host `connect.mctl.ai`
  on `/api/v1/collab*` with 503 `connect_unavailable`, AND for any other Host SHALL answer
  `/api/v1/collab*` with 404, whatever the readiness (M1b wrapper, unchanged).
- WHILE the Connect host is ready and no collaboration store is configured THE SYSTEM SHALL answer
  `/api/v1/collab*` with 404 `not_found` (M1b nil-slot behaviour, unchanged).
- THE SYSTEM SHALL serve exactly these routes under `/api/v1/collab`:
  `POST /projects`, `GET /projects`, `GET /projects/{id}`, `PATCH /projects/{id}`,
  `POST /projects/{id}/invitations`, `GET /invitations`, `DELETE /invitations/{id}`,
  `POST /invitations/{id}/decline`, `DELETE /projects/{id}/members/{prn}`,
  `POST /projects/{id}/grants`, `GET /grants`, `DELETE /grants/{id}`,
  `GET /projects/{id}/access?operation=`, `GET /identity`. No route SHALL confirm or accept an invitation or
  activate a grant.

Caller check (`collabCaller`)
- WHEN any collaboration route is called THE SYSTEM SHALL require a verified token whose audience is
  exactly the singleton Connect resource (`auth.User.IsConnectAudience()` and `TokenAudience()` equal to
  `[auth.ConnectResource]`), and SHALL otherwise answer 403 `collab_audience_refused`, even if the M1b
  router gate has already run (defence in depth).
- IF `TENANT_AUTHZ_MODE` is not `principal` THEN THE SYSTEM SHALL answer 503 `connect_unavailable` on
  every collaboration route and SHALL NOT call the store.
- IF the caller is not a human principal (`Identity().Kind != human`, including service and agent
  callers) THEN THE SYSTEM SHALL answer 403 `collab_caller_refused`.
- IF the caller's principal is unresolved (`PrincipalUnresolved()` or empty `PrincipalID()`) THEN THE
  SYSTEM SHALL answer 503 `collab_principal_unavailable` and SHALL NOT treat it as "no records".
- IF a write route is called by an agent run token (`IsAgent()`), a relayed caller (`ViaPrincipalID()`
  or `RelaySurface()` set) or a delegated caller (`ActingPrincipal()` or `DelegatingAgent()` set) THEN
  THE SYSTEM SHALL answer 403 `collab_caller_refused`, write a `denied` audit entry and SHALL NOT call
  the store.
- THE SYSTEM SHALL take the caller principal only from the verified token, never from the request
  body, query or Host header.

Projects
- WHEN `POST /projects` is called with `{tenant, title}` THE SYSTEM SHALL require tenant role `owner` on
  `tenant` for the caller's principal, read through `PrincipalMembership.MemberRolesForPrincipal` with
  no platform-admin pass, and SHALL create the project with `owner_principal` = caller and
  `owner_tenant` = `tenant`; any owner principal or owner tenant field in the body SHALL be ignored.
- IF the caller does not hold role `owner` on the named tenant THEN THE SYSTEM SHALL answer 403
  `tenant_role_forbidden`, AND IF the role cannot be read THEN THE SYSTEM SHALL answer 503
  `collab_role_unavailable`.
- WHILE the caller is neither the owner nor an active member of a project THE SYSTEM SHALL answer every
  `/projects/{id}` route of that project with 404 `collab_project_not_found`, exactly as for an absent id.
- IF a request to a `/projects/{id}` route names an `owner_principal` or `owner_tenant` that differs from
  the stored project THEN THE SYSTEM SHALL answer 404 `collab_project_not_found`.
- WHEN the owner calls `PATCH /projects/{id}` with exactly one of `title` or `archived: true` THE SYSTEM
  SHALL rename (revision unchanged) or archive (revision incremented by the store); a body with both, with
  neither, or with `archived: false` SHALL be refused with 400 `collab_invalid`.

Invitations and grants (request and de-escalation only)
- WHEN the owner calls `POST /projects/{id}/invitations` with `{recipient_principal, expires_at,
  idempotency_key}` THE SYSTEM SHALL call `RequestInvitation` and answer 201 (200 on an idempotent
  replay) with the invitation and `decide_url` = `auth.ConnectBaseURL + "/collab/invitations/" + id`.
- WHEN the owner calls `POST /projects/{id}/grants` with `{grantee_principal, operation, expires_at,
  idempotency_key}` THE SYSTEM SHALL call `RequestGrant` and answer 201 (200 on replay) with the grant and
  `decide_url` = `auth.ConnectBaseURL + "/collab/grants/" + id`.
- THE SYSTEM SHALL build every `decide_url` from `auth.ConnectBaseURL` and never from the inbound Host or
  `X-Forwarded-*` headers.
- IF any principal other than the project owner (including a platform admin or another member) calls an
  owner-only write route (`PATCH /projects/{id}`, `POST .../invitations`, `POST .../grants`,
  `DELETE /invitations/{id}`) THEN THE SYSTEM SHALL refuse without calling the store write: 403
  `collab_not_owner` for a caller who can see the record (an active member), and 404 for a caller who
  cannot (indistinguishable from absence).
- WHEN the bound recipient calls `POST /invitations/{id}/decline` THE SYSTEM SHALL call
  `DeclineInvitation`; IF the caller is not the bound recipient THEN THE SYSTEM SHALL answer 403
  `collab_wrong_recipient` with a `denied` audit entry and no state change.
- WHEN the owner removes a member, or a member removes itself (leave), with
  `DELETE /projects/{id}/members/{prn}` THE SYSTEM SHALL call `RemoveMember` and return the authority
  revision after; any other caller who can see the project SHALL get 403 `collab_not_owner`.
- WHEN the owner calls `DELETE /grants/{id}` THE SYSTEM SHALL revoke it; WHEN a verified platform admin
  (`IsAdmin()`, never relayed or delegated) calls it THE SYSTEM SHALL revoke with `adminBreakGlass=true`.
  A platform admin SHALL NOT be able to create a project for a tenant it does not own, request an
  invitation or request a grant.

Access check and identity
- WHEN `GET /projects/{id}/access?operation=X` is called THE SYSTEM SHALL answer 200 with `allowed`,
  `reason`, `authority_revision`, `grant_id` and `expires_at` from `collab.Store.Access` for the caller's
  own principal, except that reason `project_not_found` SHALL be answered 404 `collab_project_not_found`
  and an error (including `ErrOwnerRoleUnavailable`) SHALL be answered 503 `collab_role_unavailable` or
  503 `collab_store_unavailable`, never `allowed=true`.
- WHEN `GET /identity` is called THE SYSTEM SHALL return only the caller's own `principal_id` and
  display name.

Error mapping
- THE SYSTEM SHALL map every error in `internal/collab/errors.go` to exactly one HTTP status and error
  code (design.md table "Store error mapping"), including `ErrIdempotencyConflict`, `ErrAlreadyMember`,
  `ErrArchived` and `ErrWrongSigner`, and every unknown error to 503 `collab_store_unavailable` without
  leaking its text.
- THE SYSTEM SHALL return `ErrArchived` only when the store returns it, and SHALL NOT add any read that
  reveals an archived project to a caller the store would not tell.

Rate limiting
- WHILE serving collaboration routes THE SYSTEM SHALL apply a per-user limit keyed on the caller's
  principal (with the `rateLimitSubject` key for surfaces) that counts loopback peers, AND the Connect
  router's per-IP limiter SHALL continue to skip loopback peers (`skipLoopbackRateLimit`), so tool-to-REST
  calls of different users never share one bucket.

Audit
- WHEN a collaboration state change succeeds or is refused THE SYSTEM SHALL write one audit entry
  through `auditCollab` naming the caller principal, the resource owner principal and the recipient (or
  grantee) principal in separate parameters, the project id, and the authority revision after the change
  when the store returns one; refusals SHALL carry status `denied` (or `error` for 503) and the refusal
  code.
- WHEN a member is removed THE SYSTEM SHALL record in the audit entry that the store also revoked that
  member's pending invitations without its own event, marked `pending_invitations_revoked=not_reported`,
  and the gap SHALL stay listed in mctl-api#1242.

## Out of scope

- Decide pages, page callback and the platform-admin page refusal of T10 (M1d).
- MCP tools, tool-to-REST client, `cmd/api` env wiring (`COLLAB_ENABLED`, `COLLAB_UI_ENABLED`), deriving
  `ConnectRoutes.Ready`, `helm/values.yaml`, `docs/collaboration.md`, coverage matrix (M1e).
- Any change to `internal/collab` store semantics, schema or events (M1a; follow-ups #1242/#1243).
- Any change to the Connect router, audience gates, host wrapper or OAuth server beyond mounting the
  handler in the existing `Collab` slot (M1b).
- DNS, ingress, TLS, deployment, activating any flag in any environment, live client setup, M2 (#1231),
  M3 (#1232).
- Any new OAuth scope, any change to tenant membership, portal mapping or main MCP tools.

## Open questions

- Admin pass in the tenant-role check. The parent says project creation uses
  `checkTenantRoleByPrincipal`. At the merged SHA, `roleGate` (`internal/api/tenant_role.go`) passes a
  platform admin for every tenant. A project created that way is never usable, because `Store.Access`
  re-reads the owner role with no admin pass and answers `owner_role_lost`. It would still let an admin
  create projects in tenants it does not own. This slice reads the role with no admin pass (same reader,
  same 403/503 split through `decideWrittenRole`). Reviewer: confirm that this matches the parent intent
  ("admin cannot request").
- Code for `ErrWrongSigner`. The parent names `collab_wrong_recipient` only for the accept page. This
  slice maps a wrong signer to 403 `collab_wrong_recipient` on the recipient-bound decline route, and to
  403 `collab_not_owner` on the inviter-bound invitation revoke. The store itself distinguishes a wrong
  signer from not-found, so this reveals nothing beyond the store.
- Strangers on project-scoped writes. The store answers `ErrNotOwner` (and, for a self-leave,
  `ErrNotMember`) to a principal who cannot see the project, which would show that the id exists. The
  handler therefore reads `GetProjectFor` first and answers 404 to such callers. This tells a caller less
  than the store, never more. The parent T5 allows "403/404".
- Reads by relayed callers. The parent refuses agent, relayed and delegated callers on writes only, and
  allows reads "only for the human principal itself". This slice allows reads for a human principal that
  is not an agent. A relayed or delegated human reads only its own records. Connect tokens cannot be
  relayed today, so the case cannot be reached.
- Audit revision for request routes. Request routes do not change the revision, and the store does not
  return it. The audit entry records the revision observed by the pre-read as
  `authority_revision_observed`, not as the revision after the change.
- `RemoveMember` invitation gap (#1242). Recording the exact revoked invitation ids would need a store
  change (M1a scope) or a racy pre-read. This slice records `not_reported` and leaves the item open in
  #1242. Reviewer may instead ask for an M1a follow-up that returns the ids.
- Per-user budget. The parent gives no number. This slice uses 120 requests per minute per principal on
  the collab group, the same as the Connect per-IP budget. It is a code constant.
- Store wiring. Parent task 7 (`cmd/api` env and store construction) belongs to M1e. M1c adds
  `Options.CollabStore` and mounts the handler into `ConnectRoutes.Collab` when the store is set, but
  production leaves it nil. The Connect host stays 503 (`Ready` is the constant `false` in
  `cmd/api/connect.go`).
- Deployed state. mctl-api's deployed `TENANT_AUTHZ_MODE` and flags could not be observed
  (`mctl_get_service_config admins/mctl-api` returned "service not found", and no gitops values file
  exists for it). Nothing in this slice depends on the deployed state because the surface stays dark.
- The parent merge commit `e3571ca5` is not present in the shallow mctl-gitops checkout. The content
  digest was verified on the files instead.
