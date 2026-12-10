# Tasks: issue-1235-feat-agent-connect-m1a-collaboration-sto

Implements parent (issue-1230 proposal, digest `sha256:055d1195...948fb`) tasks 2 and 3 only. Every file
below is under `internal/collab/`; no other path changes. Commits carry an `Agent:` trailer.

- [ ] 1. Package skeleton: `doc.go`, `types.go` (records, state constants, `Reason` constants, limit
  constants `MaxProjectsPerOwner=10`, `MaxPendingInvitationsPerProject=20`, `MaxActiveMembersPerProject=10`,
  `MaxInvitationTTL=7*24h`, `MaxGrantTTL=30*24h`, unexported `allowedOperations` + `IsAllowedOperation`),
  `errors.go` (sentinels listed in design.md), `ids.go` (package-local ULID copied from
  `internal/principals/ulid.go`, `newID(prefix, now)`, `prn`/`cprj`/`cinv`/`cgr` regexes). — DoD: `go build
  ./internal/collab`, unit tests for id format, ULID ordering and regexes; `go vet` and `golangci-lint` clean.
- [ ] 2. Schema and store core (depends on 1): `schema.go` with the DDL in design.md (no quota, classification
  or role column), `ensureSchema` under `pg_advisory_xact_lock(hashtext('collab-schema'))`; `store.go` with
  `NewStore` over `pgshared.Open`, options `WithOwnerRoleReader`, `WithClock`, `WithTimeout`, `Close`,
  `withOwnerTx`, `withProjectTx` (`FOR UPDATE`), `bumpRevision`, `appendEvent`. — DoD: `NewStore` twice on one
  database succeeds; concurrent `NewStore` calls succeed.
- [ ] 3. Projects (depends on 2): `CreateProject` (owner advisory lock, non-archived cap), `RenameProject`,
  `ArchiveProject` (+1), `ListProjectsFor`, `GetProjectFor`. — DoD: Postgres tests for each path and refusal.
- [ ] 4. Invitations and memberships (depends on 3): `RequestInvitation` (replay before cap, pending cap
  excluding expired, self and already-member refusals, TTL bound), `ConfirmInvitation`, `AcceptInvitation`
  (member cap under the project lock, membership upsert incl. reactivating `removed`), `DeclineInvitation`,
  `RevokeInvitation` (+1), `RemoveMember` (owner remove or self leave, revokes the member's live grants, +1
  once), `ListInvitationsFor`; lazy `Effective` state on reads. — DoD: Postgres tests for every transition and
  refusal; wrong signer leaves the row byte-identical and appends no event.
- [ ] 5. Grants (depends on 4): `RequestGrant` (replay, owner, archive, allowlist, self-grant, active-member,
  TTL, expired-tuple retirement with `expired_retired` event and no revision change, partial unique index ->
  `ErrGrantExists`), `ConfirmGrant` (records `activated_revision`, grantee still active), `RevokeGrant`
  (owner or `adminBreakGlass`, +1), `ListGrantsFor`. — DoD: Postgres tests for every path.
- [ ] 6. Access (depends on 5): `OwnerRoleReader`, `Decision`, `(*Store).Access` per design.md (allowlist,
  one `REPEATABLE READ` snapshot, owner standing by stored owner principal via
  `operations.EffectiveTenantRole`, no admin pass, nil/failing reader and store errors return errors). — DoD:
  table test with one row per deny reason plus allowed; error cases return a zero `Decision` and non-nil error.
- [ ] 7. Concurrency, limits and mutation evidence (depends on 6): tests T9 and T15 below; run
  `TEST_DATABASE_URL=... go test -p 1 -race -count=3 ./internal/collab/` and the T13 mutation run; paste
  both outputs (commands, pass/fail per mutant) into the PR description. — DoD: all collab tests pass with
  `-race`; every mutant in T13 is killed; `git diff --stat` shows only `internal/collab/` files.

## Tests

All in `internal/collab/*_test.go`. Postgres tests are named `TestPG...`, skip only when
`TEST_DATABASE_URL` is unset, clean their own rows, and run with `go test -p 1`. Principals: A (owner of
tenant `ta`), B and D (collaborators), C (unrelated), all valid `prn_` ids; a fake `OwnerRoleReader`
returns configurable roles or an error. Parent test ids are kept in brackets.

- [ ] T1. [parent T2] Replay: a second `AcceptInvitation` of an accepted invitation and a second
  `ConfirmInvitation` of a confirmed one return `ErrStateConflict`; a second `ConfirmGrant` of an active grant
  returns `ErrStateConflict`; idempotent `RequestInvitation`/`RequestGrant` with the same key and arguments
  return `Replayed=true` and the same id with no new event, and with different arguments
  `ErrIdempotencyConflict`; a replay at the pending-invitation cap still returns the stored record.
- [ ] T2. [parent T3] Expiry: confirm, accept and decline after `expires_at` return `ErrExpired` and the
  stored state is unchanged (never `expired`); reads report effective state `expired`; an active grant past
  `expires_at` gives `Access` deny `grant_expired`; `ConfirmGrant` after expiry returns `ErrExpired`.
- [ ] T3. [parent T4, state part] Wrong signer: C and A accepting B's invitation, and B or C confirming A's
  invitation or grant, return `ErrWrongSigner`/`ErrNotOwner`; row and `collab_events` count unchanged.
- [ ] T4. [parent T7, Access part] Scope: `Access` with an operation outside `allowedOperations` denies
  `operation_not_allowed`; `RequestGrant` with it returns `ErrOperationNotAllowed`; B with membership and
  grant on P1 is denied on P2: `project_not_found` with revision 0 when B is not a member of P2, `no_grant`
  when B is a member of P2 without a grant there; B as active member with no grant is denied `no_grant`; a
  `pending_owner` grant gives `no_grant`; A (owner) is denied `not_member`; C on P1 and a removed member
  get `project_not_found`, identical to a nonexistent `cprj_` id, and `ErrNotFound` from every read.
- [ ] T5. [parent T8] Fence: revoke grant -> revision R+1 and `Access` denies; `RemoveMember` by owner and
  leave by B each revoke B's grants and raise the revision once; `RevokeInvitation` raises it; archive raises
  it and denies `project_archived`; owner reader returning `developer`, empty, or an unknown role denies
  `owner_role_lost`; owner reader returning an error and a nil reader return an error with `Allowed=false`;
  a cancelled context returns an error; an admin break-glass `RevokeGrant` succeeds and records the flag;
  B (non-owner) revoking returns `ErrNotOwner`.
- [ ] T6. [parent T9] Concurrency (`-race`, Postgres): N goroutines race `AcceptInvitation` vs
  `RevokeInvitation` on one invitation, `ConfirmGrant` vs `RevokeGrant` on one grant, and N parallel
  `RevokeGrant` on one grant; exactly one CAS of each conflicting set wins, losers get typed errors, no
  duplicate membership, and the sequence of `revision_after` in `collab_events` is strictly increasing with
  no repeats.
- [ ] T7. [parent T15] Limits: the 11th non-archived project of A is refused `ErrLimitProjects` and
  archiving one frees a slot; N concurrent `CreateProject` at cap-1 -> exactly one succeeds; 20 pending
  invitations succeed and the 21st is refused, while expired pending ones do not count; pending invitations
  do not block acceptance below 10 members; two concurrent accepts at 9 active members -> one succeeds, the
  other `ErrLimitMembers` with its invitation still `pending_recipient`; a second live grant for the same
  tuple -> `ErrGrantExists`; an expired `active` and an expired `pending_owner` grant are retired on renewal
  (event `expired_retired`, revision unchanged) and the new request succeeds.
- [ ] T8. Schema guard: `information_schema.columns` for the five `collab_*` tables equals the exact column
  list in design.md (no quota, classification, role or placeholder column); `NewStore` twice is idempotent.
- [ ] T9. Events: every successful mutation appends exactly one event (plus one per retired grant and none
  on refusal) whose actor, owner and recipient principals and `revision_after` match the change.
- [ ] T10. [parent T13, store/Access share] Mutation run (manual, recorded in the PR): separately remove
  (a) the recipient predicate from the accept CAS, (b) the inviter predicate from the confirm CAS,
  (c) `expires_at > now` from the accept and grant-confirm CAS, (d) the `bumpRevision` call in
  `RevokeGrant`, (e) the grant expiry check in `Access`, (f) the owner-role check in `Access`, (g) the
  member-cap check, (h) the expired-grant retirement; for each, at least one of T1-T7 fails.

## Rollback

Revert the PR. No deployed process constructs `collab.Store` in this slice, so a revert has no runtime
effect and no data to migrate. If a later slice already created the tables in some database, they are
additive and unused after a revert; drop them manually if wanted with
`DROP TABLE collab_events, collab_grants, collab_memberships, collab_invitations, collab_projects`.
