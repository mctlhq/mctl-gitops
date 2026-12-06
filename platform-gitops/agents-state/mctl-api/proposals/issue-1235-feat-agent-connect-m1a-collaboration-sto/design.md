# Design: issue-1235-feat-agent-connect-m1a-collaboration-sto

Parent: mctl-gitops `platform-gitops/agents-state/mctl-api/proposals/issue-1230-feat-agent-connect-m1-native-mcp-onboard/`
(PR #3174, merge `e3571ca5`), digest `sha256:055d11950112d4576cc8462b3968d3ed0b64d8e20b1e1e4b4be16b1063c948fb`
(recomputed by this run, matches). This slice implements parent design.md section 1 and parent tasks 2
and 3. Nothing in parent sections 2-6 is built here.

## Current state

Audited at mctl-api `6655fe204903aa05ebf74a99b83889161240c3c5` (the same SHA the parent audited).

- No collaboration code exists: `internal/collab` does not exist, and no Go file mentions `collab_` or
  `cprj_`.
- Store convention. Each Postgres store creates its own schema in its constructor; there is no
  migration runner. `internal/glovoconsent/postgres.go` `NewStore` calls `pgshared.Open(ctx, connStr)`,
  runs a `CREATE TABLE IF NOT EXISTS` schema string, keeps `now func() time.Time` and a per-call
  `timeout`, and wraps mutations in `withPrincipalTx`, which begins a transaction and takes
  `pg_advisory_xact_lock(hashtext(...))` before the change. `internal/glovo/orders/schema.go` takes an
  advisory lock around DDL so concurrent replicas do not race the schema. `internal/pgshared/pool.go`
  provides `Open` / `Release` for the shared pool.
- Advisory-lock keys: `internal/glovobasket/store.go:204` already uses
  `pg_advisory_xact_lock(hashtextextended($1, 0))`, the form the parent prescribes for the per-owner
  project cap.
- Lazy expiry and CAS precedent: `internal/workitems/action_approvals.go` never stores `expired`; reads
  derive it from `expires_at` against a Go-supplied `now`, and transitions are one `UPDATE ... WHERE
  state = ... AND expires_at > $now` compare-and-set; idempotency is a `(requested_by, idempotency_key)`
  key where a different payload is `ErrApprovalIdempotencyConflict`.
- ULIDs: `internal/principals/ulid.go` has an unexported `newULID(now)` (Crockford base32, 48-bit ms
  time + 80 random bits) and `newPrefixedID`. `internal/commerce/store.go` keeps its own copy, so a
  package-local copy is the existing convention. Principal ids are validated by the regex
  `^prn_[0-9A-HJKMNP-TV-Z]{26}$`, duplicated in `internal/glovoconsent/postgres.go:35`,
  `internal/surfaceid/store.go:232` and `internal/auth/principal_authz.go:34`.
- Owner role. `internal/api/tenant_role.go` `checkTenantRoleByPrincipal(user, tenant, min, what)`
  decides for the caller `*auth.User`, lets a platform admin pass through `roleGate`, and reads
  `h.opts.PrincipalMembership.MemberRolesForPrincipal(tenant, prn)`; `decideWrittenRole` maps a nil
  reader or read error to 503, an empty result to "not a member", and uses
  `operations.EffectiveTenantRole` + `Role.Satisfies`. `internal/api/handlers_deploy_apply.go`
  `deployOwnerCheck(tenant, principalID)` is the closer precedent for this slice: it decides for a stored
  principal, "an admin gets no pass", and distinguishes revoked from unavailable. The reader interface is
  `api.PrincipalMembershipReader` (`internal/api/tenant_authz_shadow.go:77`), implemented by
  `gitops.Reader`; `MemberRolesForPrincipal` takes no context. `internal/operations/roles.go` imports
  only `strings`, and the `operations` package imports only `internal/telemetry`, so `collab` can use
  `operations.EffectiveTenantRole` without pulling in `api` or `auth`.
- Tests. `Makefile` `test` runs `go test -p 1 ./...`; Postgres tests skip unless `TEST_DATABASE_URL`
  is set (`internal/agentregistry/store_test.go:31`). CI (`.github/workflows/validate.yml`) runs
  Postgres 16 and `go test -p 2 -exec $RUNNER_TEMP/pgtestexec ./...`, where `cmd/pgtestexec` gives each
  package binary its own disposable database; CI does not pass `-race`.

Deployed state checked:
- `mctl_get_service_config team=admins service=mctl-api`: error "service not found: admins/mctl-api".
- `mctl_list_services team=admins`: complete (`complete: true`), 8 catalogue services; mctl-api is not
  among them, so it is deployed outside the tenant service catalogue.
- `$MCTL_GITOPS_ROOT/services/*/mctl-api/values.yaml`: no such path in this checkout.
- Result: mctl-api's deployed configuration (database URL, TENANT_AUTHZ_MODE, replica count) could not
  be observed. That is a gap, not an absence. This slice does not depend on it: it adds no wiring, so no
  deployed process constructs the store and no table is created by this slice's release.

## Proposed solution

All code lives in `internal/collab`. Files:

| File | Content |
|---|---|
| `doc.go` | package comment: model, state machines, lock order, revision rule, slice boundary |
| `types.go` | `Project`, `Invitation`, `Membership`, `Grant`, `Event`, state constants, `Decision`, `Reason` constants, limit constants, `allowedOperations` |
| `errors.go` | typed sentinel errors |
| `ids.go` | package-local ULID, `newID(prefix, now)`, id/principal regexes |
| `schema.go` | DDL string and `ensureSchema` under `pg_advisory_xact_lock(hashtext('collab-schema'))` |
| `store.go` | `Store`, `NewStore`, options, `withProjectTx`, `withOwnerTx`, event append |
| `projects.go`, `invitations.go`, `memberships.go`, `grants.go` | mutations and caller-scoped reads |
| `access.go` | `(*Store).Access`, `OwnerRoleReader` |
| `*_test.go` | unit and TEST_DATABASE_URL-gated Postgres tests |

### Schema (parent design section 1, verbatim columns, no quota or classification columns)

```sql
CREATE TABLE IF NOT EXISTS collab_projects (
  id TEXT PRIMARY KEY,                        -- cprj_<ULID>
  owner_principal TEXT NOT NULL,
  owner_tenant TEXT NOT NULL,
  title TEXT NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
  authority_revision BIGINT NOT NULL DEFAULT 1 CHECK (authority_revision >= 1),
  created_at TIMESTAMPTZ NOT NULL,
  archived_at TIMESTAMPTZ);
CREATE INDEX IF NOT EXISTS collab_projects_owner ON collab_projects (owner_principal) WHERE archived_at IS NULL;

CREATE TABLE IF NOT EXISTS collab_invitations (
  id TEXT PRIMARY KEY,                        -- cinv_<ULID>
  project_id TEXT NOT NULL REFERENCES collab_projects(id),
  inviter_principal TEXT NOT NULL,
  recipient_principal TEXT NOT NULL CHECK (recipient_principal <> inviter_principal),
  state TEXT NOT NULL CHECK (state IN ('pending_owner','pending_recipient','accepted','declined','revoked')),
  expires_at TIMESTAMPTZ NOT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  decided_at TIMESTAMPTZ, accepted_at TIMESTAMPTZ,
  idempotency_key TEXT NOT NULL,
  UNIQUE (inviter_principal, idempotency_key));
CREATE INDEX IF NOT EXISTS collab_invitations_project_pending ON collab_invitations (project_id)
  WHERE state IN ('pending_owner','pending_recipient');

CREATE TABLE IF NOT EXISTS collab_memberships (
  project_id TEXT NOT NULL REFERENCES collab_projects(id),
  principal_id TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('active','removed')),
  invitation_id TEXT NOT NULL REFERENCES collab_invitations(id),
  created_at TIMESTAMPTZ NOT NULL, removed_at TIMESTAMPTZ,
  PRIMARY KEY (project_id, principal_id));

CREATE TABLE IF NOT EXISTS collab_grants (
  id TEXT PRIMARY KEY,                        -- cgr_<ULID>
  project_id TEXT NOT NULL REFERENCES collab_projects(id),
  grantee_principal TEXT NOT NULL,
  operation TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('pending_owner','active','revoked')),
  expires_at TIMESTAMPTZ NOT NULL,
  granted_by TEXT NOT NULL,
  activated_revision BIGINT,
  idempotency_key TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL, activated_at TIMESTAMPTZ, revoked_at TIMESTAMPTZ,
  UNIQUE (granted_by, idempotency_key));
CREATE UNIQUE INDEX IF NOT EXISTS collab_grants_one_live ON collab_grants (project_id, grantee_principal, operation)
  WHERE state IN ('pending_owner','active');

CREATE TABLE IF NOT EXISTS collab_events (
  project_id TEXT NOT NULL REFERENCES collab_projects(id),
  seq BIGINT NOT NULL,
  kind TEXT NOT NULL,
  actor_principal TEXT NOT NULL,
  owner_principal TEXT NOT NULL,
  recipient_principal TEXT,
  revision_after BIGINT NOT NULL,
  detail JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (project_id, seq));
```

`ensureSchema` runs the DDL in one transaction holding `pg_advisory_xact_lock(hashtext('collab-schema'))`.
The grant's operation is not constrained by a CHECK so changing the allowlist stays a Go constant change
(parent open question on the operation name); the store refuses unknown operations before insert.

### Store API

`NewStore(ctx, connStr string, opts ...Option) (*Store, error)` with `WithOwnerRoleReader(r)`,
`WithClock(func() time.Time)` (tests) and `WithTimeout(d)` (tests; default 5s like `glovoconsent`).
`Close()` releases the pool via `pgshared.Release`.

Two transaction helpers, both `pool.Begin` + deferred rollback + commit, bounded by the timeout:
- `withOwnerTx(ctx, owner, fn)`: `SELECT pg_advisory_xact_lock(hashtextextended('collab_owner:' || $1, 0))`.
  Used only by `CreateProject`.
- `withProjectTx(ctx, projectID, fn)`: `SELECT id, owner_principal, owner_tenant, authority_revision,
  archived_at FROM collab_projects WHERE id=$1 FOR UPDATE`; no row is `ErrNotFound`. Every other mutation
  uses it. Lock order is always project row then child rows; nothing takes two project locks.

Inside a project transaction, helpers `bumpRevision(tx)` (`UPDATE collab_projects SET
authority_revision = authority_revision + 1 WHERE id=$1 RETURNING authority_revision`) and
`appendEvent(tx, kind, actor, recipient, revisionAfter, detail)` (seq = `COALESCE(MAX(seq),0)+1` for the
project, safe because the project row is locked; the primary key is a second guard). Every CAS is an
`UPDATE ... WHERE id=$1 AND project_id=$2 AND state=$3 AND <bound principal> = $4 [AND expires_at > $now]`;
zero rows affected re-reads the row to return the precise error (`ErrWrongSigner`, `ErrExpired`,
`ErrStateConflict`, `ErrNotFound`) without changing it.

Mutations (each returns the record plus, where relevant, `Replayed bool` and the revision after):

| Method | Preconditions (all under lock) | Effect | Revision |
|---|---|---|---|
| `CreateProject(owner, tenant, title)` | valid prn/tenant/title; owner lock; non-archived count < `MaxProjectsPerOwner` (10) | insert, event `project_created` | starts at 1 |
| `RenameProject(id, actor, title)` | actor = owner; not archived | update title, event | unchanged |
| `ArchiveProject(id, actor)` | actor = owner; not archived | `archived_at = now`, event | +1 |
| `RequestInvitation(projectID, inviter, recipient, expiresAt, key)` | idempotency replay first; actor = owner; not archived; recipient != inviter; recipient not active member; `now < expiresAt <= now+7d`; unexpired pending count < 20 | insert `pending_owner`, event | unchanged |
| `ConfirmInvitation(id, signer)` | `pending_owner`, unexpired, signer = inviter = current owner; not archived | -> `pending_recipient` | unchanged |
| `AcceptInvitation(id, signer)` | `pending_recipient`, unexpired, signer = recipient; not archived; active members < 10 | -> `accepted`; upsert membership `active` | unchanged |
| `DeclineInvitation(id, signer)` | `pending_*`, unexpired, signer = recipient | -> `declined` | unchanged |
| `RevokeInvitation(id, actor)` | `pending_*`; actor = inviter | -> `revoked` | +1 |
| `RemoveMember(projectID, member, actor)` | membership `active`; actor = owner or actor = member (leave) | membership `removed`; that member's `pending_owner`/`active` grants -> `revoked`; event `membership_removed` or `membership_left` | +1 once |
| `RequestGrant(projectID, actor, grantee, op, expiresAt, key)` | replay first; actor = owner; not archived; op in `allowedOperations`; grantee != owner; grantee active member; `now < expiresAt <= now+30d`; retire expired live row of the tuple | insert `pending_owner`; unique violation -> `ErrGrantExists` | retire: unchanged |
| `ConfirmGrant(id, signer)` | `pending_owner`, unexpired, signer = owner; not archived; grantee still active | -> `active`, `activated_revision` = current | unchanged |
| `RevokeGrant(id, actor, adminBreakGlass)` | `pending_owner`/`active`; actor = owner or `adminBreakGlass` | -> `revoked` | +1 |

Idempotency replay: look up `(inviter, key)` / `(granted_by, key)`; same arguments (project, recipient or
grantee, operation, `expires_at`) return the stored record with `Replayed = true` before limits are
counted; different arguments return `ErrIdempotencyConflict`. The lookup runs inside the project
transaction, and the `UNIQUE` constraint turns a concurrent duplicate into a re-read rather than a second
row.

Expired-grant retirement (parent requirement "retire it under the project lock before inserting the
replacement"): `UPDATE collab_grants SET state='revoked', revoked_at=$now WHERE project_id=$1 AND
grantee_principal=$2 AND operation=$3 AND state IN ('pending_owner','active') AND expires_at <= $now
RETURNING id`, then one `expired_retired` event per retired id with `revision_after` = the unchanged
revision.

Caller-scoped reads (no lock, single statements; for M1c): `ListProjectsFor(principal)`,
`GetProjectFor(id, principal)`, `ListInvitationsFor(principal)`, `ListGrantsFor(principal)`. Each returns
only rows where the principal is owner, active member, inviter, recipient or grantee; anything else is
`ErrNotFound`/absent. Every returned record carries an `Effective` state (lazy expiry: `expired` is
computed, never stored).

Errors (`errors.go`): `ErrInvalid`, `ErrNotFound`, `ErrNotOwner`, `ErrWrongSigner`, `ErrStateConflict`,
`ErrExpired`, `ErrArchived`, `ErrSelfInvitation`, `ErrSelfGrant`, `ErrAlreadyMember`, `ErrNotMember`,
`ErrOperationNotAllowed`, `ErrGrantExists`, `ErrIdempotencyConflict`, `ErrLimitProjects`,
`ErrLimitPendingInvitations`, `ErrLimitMembers`, `ErrOwnerRoleUnavailable`. Any other database failure is
wrapped with `fmt.Errorf("collab: <step>: %w", err)` and is never one of the refusal sentinels.

### Access

```go
type OwnerRoleReader interface {
    MemberRolesForPrincipal(tenant, principalID string) ([][]string, error)
}

type Decision struct {
    Allowed           bool
    Reason            Reason // "" when allowed
    AuthorityRevision int64
    GrantID           string
    ExpiresAt         time.Time
}

func (s *Store) Access(ctx context.Context, projectID, callerPrincipal, operation string, now time.Time) (Decision, error)
```

Order: (1) operation not in `allowedOperations` -> deny `operation_not_allowed`; (2) malformed ids ->
deny `project_not_found`; (3) one read-only `REPEATABLE READ` transaction reads the project, the
caller's membership and the caller's live grant for (project, operation), so the revision and the facts
come from one snapshot: no project, or a caller who is neither the owner nor an active member ->
`project_not_found` (absence and non-membership are indistinguishable, parent "Projects"); archived ->
`project_archived`; the caller is the owner (never a member, never a grantee) -> `not_member`; no `pending_owner`/`active` row or only `pending_owner` -> `no_grant`; active but
`expires_at <= now` -> `grant_expired`; (4) owner standing: nil reader -> `ErrOwnerRoleUnavailable`;
reader error -> wrapped `ErrOwnerRoleUnavailable`; empty roles, unknown role or not `owner` per
`operations.EffectiveTenantRole` / `Satisfies(RoleOwner)` -> deny `owner_role_lost`; otherwise allowed.
Any database error at step 3 returns an error. Every deny except `project_not_found` carries the
snapshot's revision, so a caller can audit it; `project_not_found` carries revision 0 so it leaks nothing. The owner check runs only after the snapshot allows, so a
denied request never depends on GitOps availability; an allowed one always does.

`allowedOperations` is an unexported `map[string]struct{}{"agent.context.query": {}}` with an exported
`IsAllowedOperation(op string) bool` for M1c/M1e; there is no setter.

The owner is decided by stored `owner_principal`, never the caller, with no admin pass
(`deployOwnerCheck` rule). `collab` imports `internal/operations` and `internal/pgshared` only; it does
not import `internal/api` or `internal/auth`, so `api.PrincipalMembershipReader` (and `gitops.Reader`)
satisfy `OwnerRoleReader` structurally when M1c/M1e wire it.

## Alternatives

1. Put the store in `internal/workitems` next to action approvals. Rejected: the issue fixes the package
   (`internal/collab`) and the acceptance forbids changes elsewhere; the parent also rejects reusing
   `aar_` approvals (parent Alternatives 2).
2. Per-project advisory locks instead of `SELECT ... FOR UPDATE`. Rejected: the parent prescribes the
   row lock, and the row lock also yields the current revision and archive state in the same statement.
   The advisory lock is used only where no row exists yet (project creation), as the parent says.
3. Call `checkTenantRoleByPrincipal` through an adapter. Rejected: it decides for the caller and admits
   platform admins; the fence must decide for the stored owner with no admin pass. The injected
   `MemberRolesForPrincipal` reader plus `operations.EffectiveTenantRole` reproduces the same role
   arithmetic without importing `internal/api` (recorded as an open question against parent task 3's
   wording).
4. Store an `expired` state via a sweeper. Rejected: the parent and `action_approvals.go` use lazy
   expiry; a sweeper adds a moving part that can lag and would change revisions out of band.

## Platform impact

- Migrations: five new tables and their indexes, created idempotently by `collab.NewStore`. No existing
  table changes. Because this slice adds no wiring, no deployed process calls `NewStore`, so this slice's
  release creates no tables in production; M1e's wiring does, behind its flags.
- Backward compatibility: no existing package, route, tool, scope or test changes;
  `TestNewMCPServer_ToolCount` is untouched.
- Resources: none at runtime until wired. Tests add Postgres-backed cases to the existing CI job.
- Risks and mitigations:
  - Lost revision bump or missing predicate: T13 mutation run deletes each guarded predicate and the
    bump and shows a failing test for each.
  - Deadlock: one lock order (owner advisory lock only in create; otherwise one project row then its
    children); T9 runs concurrent mixes under `-race`.
  - Fail-open on read failure: Access returns an error for every unreadable source; tests inject a
    failing reader and a cancelled context.
  - Event `seq` collision: computed under the project row lock and guarded by the primary key.
  - Owner-role read has no context (existing `MemberRolesForPrincipal` shape) so it cannot be cancelled;
    Access calls it at most once per decision, only after the snapshot allows, and the store's own
    database work is already committed or rolled back by then. Its latency profile in production was
    not measured by this run.
