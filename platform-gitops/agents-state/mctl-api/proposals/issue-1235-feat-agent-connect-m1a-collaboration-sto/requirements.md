# Agent Connect M1a: collaboration store and Access decision (slice of #1230)

## Context

mctlhq/mctl-api#1235 is the first of five bounded slices (M1a-M1e) that replace the single-pass
implementation of mctlhq/mctl-api#1230. The #1230 implementer run ended `refused-scope` on 2026-12-02,
and the owner decided the same day to split M1 into slices, each with its own proposal and its own
digest-bound approval. This slice builds only the persistence and decision core: a new
`internal/collab` package that holds collaboration projects, invitations, memberships, grants and an
append-only event log in Postgres, and the `Access` decision that M1c (REST), M1e (MCP) and later M2/M3
call as their single fence. It has no HTTP, OAuth, MCP, page or `cmd/api` wiring.

The parent specification is authoritative and is not redesigned here: mctl-gitops
`platform-gitops/agents-state/mctl-api/proposals/issue-1230-feat-agent-connect-m1-native-mcp-onboard/`
(PR #3174, merge commit `e3571ca5`), content digest
`sha256:055d11950112d4576cc8462b3968d3ed0b64d8e20b1e1e4b4be16b1063c948fb`. This run recomputed that
digest from the files with `scripts/proposal-content-digest.py` and it matched. The slice implements
parent design.md section 1 ("New package `internal/collab` (store + domain)"), parent tasks.md tasks 2
and 3, and the store/Access share of parent tests T2, T3, T4, T7, T8, T9, T13 and T15. Where this
proposal states something, it cites the parent requirement it comes from; where the parent and the code
at mctl-api `6655fe20` disagree, the disagreement is listed under Open questions and is not resolved by
changing the contract.

## User stories

- AS the M1c REST implementer I WANT a store whose every mutation is one serialized, compare-and-set
  transaction with typed refusal errors SO THAT handlers only map errors to status codes and never
  re-implement authorization.
- AS a project owner I WANT a revocation, a member leaving or an archive to raise the project's
  authority revision in the same transaction SO THAT no later read can be served on the old authority.
- AS the M2/M3 implementer I WANT one `Access` call that returns allowed or denied with a reason and the
  current authority revision, and an error when anything it needs cannot be read, SO THAT a data read and
  its release are both fenced by the same full decision.
- AS a platform operator I WANT fixed, code-constant limits enforced under locks SO THAT concurrent
  callers cannot exceed them and no quota or classification state exists to manage.

## Acceptance criteria (EARS)

Package boundary (issue Acceptance)
- THE SYSTEM SHALL add the collaboration store and decision only in the new package `internal/collab`;
  no file outside `internal/collab` SHALL change in this slice.
- THE SYSTEM SHALL create its five tables (`collab_projects`, `collab_invitations`,
  `collab_memberships`, `collab_grants`, `collab_events`) and their indexes idempotently
  (`CREATE ... IF NOT EXISTS`) when `collab.NewStore` runs, under a schema advisory lock, so two
  replicas starting together cannot race the DDL.
- THE SYSTEM SHALL NOT create any quota, per-grant limit, data-classification or placeholder column
  (parent requirements "Configurable per-grant quotas and multi-level data classification").
- THE SYSTEM SHALL NOT store a membership role column; a membership row can only mean "collaborator"
  (parent design section 1).

Identifiers and inputs
- WHEN a project, invitation or grant is created THE SYSTEM SHALL give it an id of `cprj_`, `cinv_` or
  `cgr_` followed by a 26-character Crockford ULID.
- IF a principal argument does not match `^prn_[0-9A-HJKMNP-TV-Z]{26}$` or an id argument does not match
  its prefix pattern THEN THE SYSTEM SHALL refuse with `ErrInvalid` (mutations) or deny with reason
  `project_not_found` (Access) without querying for it.

Serialization and compare-and-set (parent design section 1)
- WHEN any mutation of an existing project's state runs THE SYSTEM SHALL first take
  `SELECT ... FROM collab_projects WHERE id = $1 FOR UPDATE` in the same transaction, and SHALL apply
  the child-row change as one `UPDATE ... WHERE` whose predicate includes the expected state, the bound
  principals and, for pending records, `expires_at > now`.
- WHEN two mutations of one project race THE SYSTEM SHALL let exactly one compare-and-set succeed and
  SHALL refuse the other with a typed error, leaving no partial change.
- WHEN a grant is revoked, a membership is removed or left, an invitation is revoked or the project is
  archived THE SYSTEM SHALL increment `authority_revision` by exactly one in the same transaction, so the
  revision never decreases or repeats.
- WHEN any state change commits THE SYSTEM SHALL have appended, in the same transaction, one
  `collab_events` row naming the actor, the project owner and the recipient/grantee principals
  separately, the event kind and `revision_after`.

Projects and the per-owner limit
- WHEN a project is created THE SYSTEM SHALL record `owner_principal` and `owner_tenant` exactly as the
  caller-supplied, already-verified values passed to the store, with `authority_revision = 1`.
- WHEN a project is created THE SYSTEM SHALL take
  `pg_advisory_xact_lock(hashtextextended('collab_owner:' || owner_principal, 0))`, count the owner's
  non-archived projects and refuse the 11th with `ErrLimitProjects`.
- IF a principal is neither the owner nor an active member of a project THEN THE SYSTEM SHALL answer
  reads of that project, its invitations and its grants with `ErrNotFound`, exactly as for an absent id.
- IF a mutation that adds authority (invitation request, confirm, accept, grant request, grant confirm)
  targets an archived project THEN THE SYSTEM SHALL refuse it with `ErrArchived`; reductions (revoke,
  remove, leave) SHALL remain possible.

Invitations
- WHEN the project owner requests an invitation THE SYSTEM SHALL create one `pending_owner` invitation
  bound to one project, one recipient, the inviter and an `expires_at` no later than 7 days ahead.
- IF the inviter is not the project owner THEN THE SYSTEM SHALL refuse with `ErrNotOwner`; IF the
  recipient equals the inviter THEN `ErrSelfInvitation`; IF the recipient is already an active member
  THEN `ErrAlreadyMember`.
- WHEN an invitation is requested THE SYSTEM SHALL count, under the project row lock, the project's
  unexpired `pending_owner` and `pending_recipient` invitations and refuse the 21st with
  `ErrLimitPendingInvitations`; expired rows SHALL NOT count, and pending invitations SHALL NOT consume
  active-member slots.
- WHEN the bound inviter confirms an unexpired `pending_owner` invitation THE SYSTEM SHALL move it to
  `pending_recipient`.
- WHEN the bound recipient accepts an unexpired `pending_recipient` invitation THE SYSTEM SHALL, in one
  transaction under the project row lock, check that fewer than 10 memberships are active, move the
  invitation to `accepted` and make the recipient's membership `active` (inserting it, or reactivating a
  `removed` row).
- IF acceptance would exceed 10 active members THEN THE SYSTEM SHALL refuse with `ErrLimitMembers` and
  leave the invitation `pending_recipient`.
- IF the signer of a confirm is not the bound inviter, or the signer of an accept or decline is not the
  bound recipient, THEN THE SYSTEM SHALL refuse with `ErrWrongSigner`, write nothing and leave the
  invitation unchanged.
- IF an invitation is `accepted`, `declined` or `revoked`, or is past `expires_at`, THEN THE SYSTEM SHALL
  refuse any further confirm, accept or decline with `ErrStateConflict` or `ErrExpired`; `expired` SHALL
  never be stored (lazy expiry).
- WHEN the inviter revokes a pending invitation THE SYSTEM SHALL move it to `revoked` without any further
  confirmation.

Memberships
- WHEN the owner removes an active member, or the member removes itself (leave), THE SYSTEM SHALL in one
  transaction set the membership `removed`, revoke every `pending_owner` and `active` grant of that member
  on the project, and increment the revision once.
- IF any other principal tries to remove a membership THEN THE SYSTEM SHALL refuse with `ErrNotOwner`.

Grants
- WHEN the project owner requests a grant THE SYSTEM SHALL require the grantee to be an active member,
  the grantee to differ from the owner, the operation to be in `allowedOperations`
  (`{"agent.context.query"}`) and `expires_at` to be no later than 30 days ahead, and SHALL create a
  `pending_owner` grant.
- WHEN a grant is requested for a (project, grantee, operation) whose stored `pending_owner` or `active`
  grant is already expired THE SYSTEM SHALL first, under the project lock, set that row `revoked` with
  event kind `expired_retired` and no revision change, so the expired record never blocks renewal.
- IF an unexpired `pending_owner` or `active` grant exists for the same (project, grantee, operation)
  THEN THE SYSTEM SHALL refuse with `ErrGrantExists`, backed by a partial unique index
  `WHERE state IN ('pending_owner','active')`.
- WHEN the project owner confirms an unexpired `pending_owner` grant whose grantee is still an active
  member THE SYSTEM SHALL move it to `active` and record `activated_revision` = the project's current
  revision.
- IF a principal other than the project owner requests or confirms a grant THEN THE SYSTEM SHALL refuse
  with `ErrNotOwner`.
- WHEN the project owner revokes a `pending_owner` or `active` grant, or the caller layer asserts a
  platform-admin break-glass revoke, THE SYSTEM SHALL move it to `revoked` and increment the revision.

Idempotency
- WHEN an invitation or grant request repeats an idempotency key of the same requester with identical
  arguments THE SYSTEM SHALL return the stored record marked replayed and change nothing, before any limit
  is counted; WHEN the same key is used with different arguments THE SYSTEM SHALL refuse with
  `ErrIdempotencyConflict`.

Access decision (parent design section 1, parent task 3)
- WHEN `Access(ctx, projectID, callerPrincipal, operation, now)` is called THE SYSTEM SHALL return
  `Allowed = true` only if all hold in one read snapshot: the operation is in `allowedOperations`; the
  project exists and is not archived; the caller has an `active` membership; an `active` grant exists for
  (project, caller, operation) with `expires_at > now`; and, read afterwards through the injected owner
  role reader, the project owner still holds tenant role `owner` on `owner_tenant`.
- WHEN `Access` returns for a caller who is the owner or an active member THE SYSTEM SHALL carry the
  project's `authority_revision` read in that snapshot, and, when allowed, the grant id and its
  `expires_at`.
- IF the caller is neither the project owner nor an active member, or the project does not exist, THEN
  THE SYSTEM SHALL deny with `project_not_found` and revision 0, so `Access` does not reveal that a
  project exists; the owner itself is denied `not_member`.
- WHILE any condition fails THE SYSTEM SHALL return `Allowed = false` with exactly one reason from the
  closed set `operation_not_allowed`, `project_not_found`, `project_archived`, `not_member`, `no_grant`,
  `grant_expired`, `owner_role_lost`.
- IF the store cannot be read, the owner role reader is not configured, or the owner role reader returns
  an error THEN THE SYSTEM SHALL return a non-nil error and a zero Decision, never `Allowed = true`.
- THE SYSTEM SHALL decide the owner's standing by the owner's principal id, never by the caller, and a
  platform admin SHALL get no pass in this check (same rule as `deployOwnerCheck` in
  `internal/api/handlers_deploy_apply.go`).
- WHILE a caller has a membership in project P1 and a grant only on P1 THE SYSTEM SHALL deny `Access` on
  every other project.

Limits (parent requirements "fixed server-side limits")
- THE SYSTEM SHALL define the limits as Go constants, never per-record fields: 10 non-archived projects
  per owner principal, 20 unexpired pending invitations per project, 10 active members per project, one
  `pending_owner`/`active` grant per (project, grantee, operation), invitation TTL at most 7 days, grant
  TTL at most 30 days.

## Out of scope

- HTTP routes, `collabCaller`, refusal status codes, the `internal/audit` entries (including the `denied`
  audit entry of parent T4), OpenAPI (M1c).
- Tenant-role checks of the caller at project creation (`checkTenantRoleByPrincipal`), audience and caller
  kind checks (M1c); the store trusts the principal and tenant arguments it is given.
- Connect endpoint, OAuth resource/audience, host routing, isolated registry (M1b); decide pages (M1d);
  MCP tools, `cmd/api/main.go` and helm wiring, docs, pilot template (M1e).
- Any change to `.github/workflows`, the `Makefile`, `helm/`, or any file outside `internal/collab`.
- Quotas, classification, M2 data access, M3, DNS/TLS/ingress, flags, deployment, live client setup.

## Open questions

- Store creation wiring. The issue allows "migration wiring needed to create the tables idempotently".
  The repo has no migration runner: each store creates its schema in its constructor
  (`internal/glovoconsent/postgres.go` `NewStore`, `internal/workitems/store.go`). This slice follows that
  and changes no file outside `internal/collab`; the tables are therefore first created when M1e wires
  `collab.NewStore` into `cmd/api/main.go`. Assumed acceptable.
- Owner-role source. Parent task 3 says "adapter over `checkTenantRoleByPrincipal` logic". At `6655fe20`
  that function decides for the CALLER (`*auth.User`) and lets a platform admin pass (`roleGate`); the
  Access check must decide for the stored OWNER principal and give no admin pass. This proposal injects an
  `OwnerRoleReader` with the `MemberRolesForPrincipal(tenant, principalID) ([][]string, error)` shape of
  `api.PrincipalMembershipReader` and decides with `operations.EffectiveTenantRole`, the same rule as
  `deployOwnerCheck`. Recorded as a parent/code disagreement, resolved toward the parent's stated intent
  (owner standing, read errors fail closed).
- `collab.Access` form. The issue writes a package-level `collab.Access(ctx, projectID, callerPrincipal,
  operation, now)`. It needs the store and the role reader, so it is implemented as the method
  `(*Store).Access` with exactly that argument list; the reader is a store option.
- Which transitions increment the revision. The parent lists only reductions (grant revoke, membership
  remove/leave, invitation revoke, archive), while parent design section 1 also says "when authority
  shrinks or changes". This slice increments only on the listed reductions; title rename, invitation
  confirm/accept/decline and grant activation do not increment (activation records the current revision
  in `activated_revision`). Every M2/M3 consumer must re-run the full `Access`, which the parent requires.
- Access deny reason for non-members. The parent lists no reason vocabulary. This slice answers a caller
  who is neither owner nor active member with `project_not_found` (revision 0), matching the parent's
  "forged owner is indistinguishable from absence" rule for reads; M1c maps it to 404.
- Idempotency on project creation. The parent schema has `idempotency_key` only on invitations and
  grants. This slice adds none to projects; a retried create can make a second project within the cap.
- Break-glass revoke. The parent allows a platform admin to revoke a grant. The store cannot verify admin
  status, so `RevokeGrant` takes an `AdminBreakGlass bool` the caller layer (M1c) sets only from the
  verified `auth.User`; the event records the actor and the flag.
- CI evidence for T9 `-race`. CI (`.github/workflows/validate.yml`) runs `go test -p 2 -exec pgtestexec
  ./...` with TEST_DATABASE_URL set but without `-race`, and only the bridge has a fail-closed
  "no SKIP" step. Adding a collab step would touch `.github/`, which the issue forbids; the `-race` run is
  therefore executed by the implementer and recorded in the PR. A follow-up CI step can be proposed by M1e.
- The parent pinned merge commit `e3571ca5` is not present in this run's shallow mctl-gitops checkout; the
  content digest was verified on the files instead.
