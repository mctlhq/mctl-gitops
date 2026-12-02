# Agent Connect M1: native MCP onboarding, collaboration invitations and scoped project grants

## Context

mctlhq/mctl-api#1230 is the P0 delivery slice of MCTL Agent Connect (mctlhq/.github#453). Two ordinary,
non-admin users on separate accounts must be able to connect their existing native MCP clients (Claude Code
and Codex) to the one MCTL remote MCP endpoint (`/mcp` of mctl-api) with individual OAuth. One user can then
invite the other into a specifically selected collaboration project and grant read/query access
(candidate operation `agent.context.query`) to that project only. The invitation must not give tenant-wide
access, must not map the collaborator to a tenant role or platform admin, and must not grant raw
cross-tenant WorkItem access.

Today mctl-api has no collaboration concept: a human's authority is its GitOps tenant membership
(`auth.PrincipalAuthz`, `members[].principalId` + `role`) or ADMIN_PRINCIPALS. Collaboration therefore needs
its own default-deny membership and grant records, decided by a trusted human surface (a fresh-sign-in page
like the deploy approval page), with a monotonically increasing authority revision that M2/M3 consume as
their fence. The issue is planning-only until owner GO; this proposal is the bounded implementation
proposal the issue asks for. It keeps every feature dark by default and authorizes no deployment or live
client setup.

## User stories

- AS a project owner (a non-admin human with tenant role `owner`) I WANT to create a collaboration project
  bound to my tenant SO THAT there is an exact, named resource I can share instead of my whole tenant.
- AS a project owner I WANT to invite one specific other person, confirmed by me on a trusted page, SO THAT
  only that person can join and an agent acting for me cannot invite on my behalf.
- AS an invited person I WANT to accept the invitation by signing in myself SO THAT nobody else (and no
  agent holding my token) can accept it for me.
- AS a project owner I WANT to grant a collaborator one operation on one project with an expiry, a quota
  and a classification ceiling, and revoke it at any time, SO THAT access is least-privilege and stops
  immediately when I want it to.
- AS a collaborator using Claude Code or Codex I WANT MCP tools that show my own identity, collaborations
  and grants SO THAT I can verify what I can and cannot do without the tool being able to grant anything.
- AS the M2/M3 implementer I WANT one access-check contract that returns a decision plus the project's
  authority revision SO THAT later data access re-checks the same fence.

## Acceptance criteria (EARS)

Feature gate and surface
- WHILE `COLLAB_ENABLED` is not `true` THE SYSTEM SHALL answer every `/api/v1/collab/*` route with
  503 `collab_unavailable` and SHALL NOT mount the `/collab/*` decide page routes.
- WHILE `TENANT_AUTHZ_MODE` is not `principal` THE SYSTEM SHALL answer every collaboration route with 503
  `collab_unavailable`, even when `COLLAB_ENABLED` is `true`.
- WHILE the collaboration MCP tools are registered THE SYSTEM SHALL NOT list them in
  `docs/portal-allowlist.json` (no shared-portal exposure in this slice).
- THE SYSTEM SHALL NOT add a new OAuth scope; `scopes_supported` SHALL remain `["mctl"]`.

Authentication and caller identity
- WHEN a collaboration route is called THE SYSTEM SHALL require a human caller with a resolved canonical
  principal (`prn_...`) whose token audience is this API's access audience, and SHALL refuse tokens minted
  for a downstream resource (support, Glovo) with 403 `collab_audience_refused`.
- IF the caller is an agent run token, a relayed user or a delegated user (`acting principal` set) THEN THE
  SYSTEM SHALL refuse every collaboration write with 403 `collab_caller_refused`; reads of the caller's own
  state SHALL remain allowed only for the human principal itself.
- IF the caller's principal or tenant membership cannot be read THEN THE SYSTEM SHALL answer 503 and SHALL
  NOT treat the failure as "not a member".

Projects
- WHEN a human creates a project for tenant T THE SYSTEM SHALL require tenant role `owner` on T by principal
  (`checkTenantRoleByPrincipal`) and SHALL record `owner_principal` = caller principal and `owner_tenant` = T,
  never values taken from the request body for the owner.
- IF a request names an owner principal or owner tenant that differs from the stored project THEN THE
  SYSTEM SHALL refuse with 404 `collab_project_not_found` (forged owner is indistinguishable from absence).
- WHILE a principal is neither the project owner nor an active member THE SYSTEM SHALL answer reads of that
  project with 404 `collab_project_not_found`.

Invitations
- WHEN the project owner requests an invitation THE SYSTEM SHALL create a `pending_owner` invitation bound
  to exactly one project, one recipient principal, one inviter and one expiry (at most 7 days), and return
  a `decide_url`; the invitation SHALL grant nothing until confirmed.
- WHEN the owner confirms the invitation on the decide page after a fresh ZITADEL sign-in (prompt=login,
  max_age=0) as the inviting principal THE SYSTEM SHALL move it to `pending_recipient`.
- WHEN the recipient accepts on the accept page after a fresh sign-in whose resolved principal equals the
  bound recipient THE SYSTEM SHALL atomically move the invitation to `accepted` and create one active
  membership, in one transaction.
- IF the signed-in principal is not the bound recipient THEN THE SYSTEM SHALL refuse with
  `collab_wrong_recipient`, leave the invitation unchanged and write a `denied` audit entry.
- IF an invitation is accepted, revoked, declined or past `expires_at` THEN THE SYSTEM SHALL refuse any
  further confirm or accept (single use; lazy expiry, never stored as `expired`).
- IF the inviter and the recipient are the same principal THEN THE SYSTEM SHALL refuse the invitation.

Grants
- WHEN the project owner requests a grant THE SYSTEM SHALL require the grantee to be an active member and
  the operation to be in the allowed set (`agent.context.query` only in M1), and SHALL create a
  `pending_owner` grant with expiry (at most 30 days), a daily quota and a classification ceiling, plus a
  `decide_url`.
- WHEN the owner confirms the grant on the decide page after a fresh sign-in THE SYSTEM SHALL activate it
  and record the project's authority revision at activation.
- IF any principal other than the project owner requests or confirms a grant (including a platform admin
  or another member) THEN THE SYSTEM SHALL refuse with 403 `collab_not_owner`.
- IF the grantee equals the owner THEN THE SYSTEM SHALL refuse the grant.

Access check and fence
- WHEN `GET /api/v1/collab/projects/{id}/access?operation=X` is called THE SYSTEM SHALL answer `allowed`
  true only if: the caller is an active member, an active, unexpired grant exists for (project, caller, X),
  the grant's classification ceiling is at least the project's current classification, the owner still
  holds tenant role `owner` on `owner_tenant`, and the project is not archived; the answer SHALL carry
  the current `authority_revision`.
- WHEN a grant is revoked, a membership is removed or left, an invitation is revoked, the project
  classification is raised or the project is archived THE SYSTEM SHALL increment `authority_revision` in
  the same transaction as the change.
- WHILE a grant is revoked or expired THE SYSTEM SHALL answer every access check for it with
  `allowed=false` and a reason.
- WHEN two changes to one project race THE SYSTEM SHALL serialize them on the project row so that exactly
  one succeeds for any compare-and-set and the revision never decreases or repeats.

Revocation
- WHEN the project owner revokes a grant, membership or invitation (REST, MCP or page) THE SYSTEM SHALL
  apply it immediately without a decide page, because revocation only reduces authority.
- WHEN a member leaves a project THE SYSTEM SHALL remove the membership and revoke all of that member's
  grants on the project in one transaction.

MCP tools
- THE SYSTEM SHALL expose MCP tools that list and read only the caller's own projects, invitations,
  memberships and grants, check the caller's own access, request (never decide) invitations and grants,
  and revoke; no MCP tool SHALL confirm an invitation, accept one or activate a grant.

Audit
- WHEN any collaboration state changes or is refused THE SYSTEM SHALL write an audit entry naming the
  caller principal, resource owner principal and recipient principal separately, the project id and the
  authority revision after the change.

## Out of scope

- Project data ingestion, data sources, and the actual `agent.context.query` execution (M2).
- Subscription inference, automation, public enrollment, any change to signup.
- The deferred MCP gateway (mctlhq/.github#236/#237) and Local Bridge.
- Any new OAuth scope, any change to tenant membership in GitOps, any shared-portal exposure.
- Live client setup, linking, deployment, pilot runs; enabling the flags in production.
- Cross-repo UI work (mctl-portal / mctl-web); the trusted UX lives in mctl-api's server-rendered pages.
- Quota consumption accounting (M1 stores the quota; M2 enforces it when queries happen).

## Open questions

- How does an inviter name the recipient? M1 assumes the recipient's canonical principal id (`prn_...`,
  shown by `mctl_whoami`) shared out of band. Inviting by verified GitHub login or e-mail via
  `external_identities` would be friendlier but adds an identity-resolution surface; deferred.
- Is `agent.context.query` the final operation name? M1 hard-codes a one-element allowlist so changing it
  is a constant change.
- Must the project owner be tenant role `owner`, or is `developer` enough to create a project? M1 assumes
  `owner` (least privilege).
- Can the platform admin revoke (break-glass) but never grant? M1 assumes yes.
- Classification vocabulary: M1 assumes `internal` < `confidential` < `restricted`; owner decision needed.
- Owner decision and research disposition of mctlhq/.github#454 are prerequisites the issue names; this
  proposal does not assume their content beyond the issue text.
- mctl-api's deployed configuration (TENANT_AUTHZ_MODE, ZITADEL client wiring, whether the deploy approval
  page is enabled) could not be observed from this run; see design.md.
