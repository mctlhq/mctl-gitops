# Tasks: issue-661-w1b-r12f-fence-in-flight-authorize-conse

Preconditions: implementation starts only after a fresh, digest-bound owner
approval of this revision. Approval does not cover D1, D2 or D3
(requirements.md). Work on a branch (not starting with `_`), conventional
commits, a PR with a merge commit, never a commit to `main`. No OAuth activation,
release, tag or production change is part of these tasks.

- [ ] 1. Migration `migrations/1755400000000_oauth-request-fence.mjs`, `up` and
  `down` as in design.md. Record in its header the provider facts and line numbers
  it relies on, and the new lock order.
  — DoD: applies, reverts and re-applies on PostgreSQL 16 and 17; `down` leaves
  columns, constraints, indexes, triggers, functions and privileges identical to
  the #656 schema.
- [ ] 2. Pure module `server/academy/oauth-fence.mjs` (`needsFence`,
  `isAuthorizationCodeRow`, `stampCodeValue`, `oauthFencePlugin`).
  — DoD: unit tests for path matching (including a trailing slash and an encoded
  path, which must not produce an unfenced code), non-code rows, malformed stamps,
  values not ending in `}`, byte identity of everything before the splice.
- [ ] 3. Wire `server/auth.mjs` (depends on 2): scope, capture in
  `handleAuthRequest`, 503 on capture failure for `/oauth2/consent`, verification
  hook and plugin only when `mcpAuth.config` is set. Do not touch
  `githubSignInScope`, the sign-in hooks or `MCP_AUTH_INVARIANTS`.
  — DoD: `auth-options-fingerprint.json` unchanged; the flag-on fixture regenerated
  with `scripts/gen-auth-fixtures.mjs`, its diff showing only the verification
  hook and the `academy-oauth-fence` plugin.
- [ ] 4. Route `revokeOnce` (depends on 1): pair lock first, record the change
  after the sweep, as in design.md.
  — DoD: existing connections tests pass unchanged except fixtures.
- [ ] 5. Tests below (depends on 1-4). The four new files are added to
  `test:server`.
  — DoD: green on PostgreSQL 17 in CI and on PostgreSQL 16 by a manual run recorded
  on the PR (CI runs `test:server` on 17 only; the image smoke job boots on 16);
  `npm run lint`, `npm run format:check` and `npm run typecheck` (including
  `check-shared-types`) green; each mutation in the table turns at least one named
  test red, recorded on the PR; the behaviour tests listed as red on `f528d1f` are
  shown red there.
- [ ] 6. Adapt existing tests without dropping assertions (depends on 1-4); list
  below.
- [ ] 7. Docs (depends on 1-4): a short note next to the #656 revocation notes
  covering the definitions, D1-D3, the activation rule, the rollback order (flag off
  on every pod first; keep the migration file), the restore remedy, the
  major-upgrade rule (application stopped, or flag off with no request in flight)
  and the row-lock race, with revocation's exposure to it;
  check `PRIVACY.md` for the new table. Record for the consent UI task that it
  must block double submission and handle both the consent-page redirect and
  `error=server_error`.
- [ ] 8. Review (depends on 5-7): `claude-review.yml` with no unaddressed P1/P2,
  plus an independent SQL and security review pinned to the head SHA, covering the
  soundness argument, lock order, residuals and D1-D3. Stop at review: no merge,
  release or activation without a separate owner decision.
- [ ] 9. Release prerequisites (depends on 8, before any separately approved
  release; not an activation GO): design.md "Release gate" is satisfied and
  reported on #661, with the request that #634 record it and the B6 constraint
  (never delete `academy_oauth_pair_fence` rows). The gate includes the
  `pg_control_system()` privilege check, the major-upgrade rule and the
  report of the PostgreSQL row-lock race ("Not covered (3)"), stating that this
  change newly exposes revocation and the D2 operator rule to it. B5 additionally
  needs the owner's
  recorded answers to D1 and D2.
  — DoD: each item of the gate has linked evidence; nothing is released by this
  task.
- [ ] 10. File a separate issue for the sign-out deadlocks that predate this
  change (design.md, "Not covered (2)"), asking for a read of the trigger order in
  the deployed database (depends on 8).
  — DoD: the issue exists and is linked from #661; no fix is part of this
  proposal.

## Tests

Throwaway databases, synthetic users and clients, provider endpoints for every
grant in the behaviour file, holds via `tests/helpers/oauth-hold.mjs` or a
`test_hold` advisory-lock trigger. No sleeps for ordering; every wait bounded.

### `tests/oauth-fence.test.mjs` (behaviour)

A "stale" assertion means: the held request leaves consent rows, codes and ledger
exactly as the interleaved action left them, answers no code, and answers the
consent page or `error=server_error`.

Actions: revoke; revoke then fresh full consent; revoke then fresh narrow
consent; narrow; narrow then widen; direct consent delete.

| Test | Scenario | Guard it protects |
|---|---|---|
| F1 (24) | consent POST held before session read, consent read, consent update, code insert; each action | consent and code staleness checks |
| F2 (18) | authorize held before session read, consent read, code insert; each action | code staleness check, capture at request start |
| F3 | first-time POST held before insert; another tab consents; revoke | consent insert check |
| F4 | first-time POST held before insert; revoke with no consent row | route records a change with no row |
| F9 | two first-time POSTs; the stale one adds no row | creation counts as a change |
| F10 (2) | codes via `/oauth2/continue` and via the post-sign-in hook on a GitHub callback, with revoke and re-consent held between | capture set |
| F11 (3) | account and client deletion against held requests; no record left for a deleted account | cascade handling, cleanup |
| F12 | capture fails: sign-in succeeds, no code, no consent write, 503 on consent | fail-closed capture |
| F13 (4) | fresh grants succeed after every change and exchange; narrowing submission gets its code; 12 concurrent authorizes; unchanged re-approval refuses nothing; other pairs unaffected | no false lock-out, nonce exemption, isolation |
| F14 (2) | `academyFence` stored NULL; stamp appended last; client-supplied stamp ignored | carrier |
| F15 (3) | unstamped additions and unreadable stamps rejected; unstamped removal written and refuses an in-flight request; unstamped scalar or `null` JSON values, resources, claims and `referenceId` changes rejected; a pair move rejected with and without a stamp; pure removals written | unfenced writers, array check, immutable pair |
| F16, F17 | page opened before revocation; the same signed query submitted after a narrowing and after two revocations; its lifetime is 600 s | documents D1 |
| F18 | non-code rows written through `internalAdapter.createVerificationValue` (including near misses of the code shape) are stored with the same identifier and value, byte for byte | verification hook scope |
| F19 | a backfilled (empty) record behaves as never changed | backfill semantics |
| F20 | a code row with an unreadable stamp is rejected and no part of the value appears in the error | no echo |
| F21 | a record naming a transaction id of another cluster blocks nothing; the same id recorded as this cluster's still refuses (the known limit) | restore handling |
| F22 | `/sign-in/social` captures a stamp, `get-session` does not | capture set |
| F23 | a transaction rewrites the record to its own transaction id under another cluster identifier, then narrows without a stamp: a request in flight gets no code | cluster check of the unfenced record |

`tests/oauth-fence-off.test.mjs`: with the flag off, sign-in, callback and
authorize paths issue no capture query; no verification hook and no fence plugin
are registered.

Red on unchanged `f528d1f` (observed, 48 of 68, identical on 16 and 17): every
test of the behaviour file **except** these 20, which cover what #656 already
refuses or preserved behaviour: F1 "before its consent update" with revoke, revoke
then narrow, direct delete (3); F2 "before the session read" and "before its
consent read" with revoke, revoke then narrow, narrow, direct delete (8); F11 held
requests across account and across client deletion (2); F13 (4); F16; F17; F18.
The flag-off file passes there by construction. F19, F21 and F23 are red there
only because the table does not exist.

To add in the implementation: a ZITADEL callback case for F10; ordinary GitHub,
Google and ZITADEL sign-in with the capture failing; unit tests of
`stampCodeValue`.

### `tests/oauth-fence-locks.test.mjs` (concurrency)

L1, the pairwise matrix, so that it can be built without the prototype:

- **Seeds** (3): `granted` (one consent, one code, one refresh and one access row;
  the access row has no `refreshId`, because the seed inserts both with the plain
  token insert operation, so a refresh deletion cascades to no access row);
  `unconsented` (nothing for the pair); `duplicated` (as granted, but two consent
  rows of the pair, the first stored with the id that sorts last).
- **Operations**, each as its application or operator statements: code insert
  (stamped); consent insert (stamped); consent narrow and consent rewrite wide
  (stamped update by pair; `granted` and `unconsented` only); update row 0 and
  update row 1 (stamped narrowing of one row by id; `duplicated` only); unstamped
  narrow (by pair); consent delete (bare `DELETE` by pair); route revoke (the four
  statements of `revokeOnce`, one transaction); account deletion; client deletion;
  sign-out; access insert; refresh insert; refresh-family delete; code-replay
  delete.
- **Pairs and holds**: every ordered pair of the operations of a seed; the first is
  held after each of its statements and at each of these row triggers (a test
  trigger that takes a shared advisory lock the observer holds exclusively; `aa_`
  names fire before the application's triggers, `zz_` after): `oauthConsent` before
  insert (aa, zz), before update (aa, zz), after update (aa, zz), before delete
  (aa), after delete (aa); `academy_oauth_pair_fence` before update (aa), after
  update (zz), after delete (zz); `academy_oauth_grant` before insert (aa), after
  delete (aa); `oauthRefreshToken` before delete (aa); `user` before delete (aa,
  zz); `oauthClient` before delete (aa, zz); `verification` before insert (aa, zz).
  A trigger the first operation never reaches is skipped. Both stamps are taken
  before either operation starts. The second runs in its own transaction; the test
  waits until it finishes or waits on a lock, then releases.
- **Assertions**: no `40P01`, `55P03` or `57014`; no failed revocation, consent
  delete, account or client deletion, sign-out or unstamped narrow; no grant without
  consent, consent without record, code without grant, or record of a deleted user;
  nothing survives a successful removal against a stamped write; no duplicate
  first-time consent; a narrowing that landed is not re-widened.
- **Counted and printed, not hidden**: D2 (consent delete against consent insert
  with a survivor; 12 cases) and, in `duplicated` only, `40P01` between a bare
  multi-row statement (unstamped narrow, consent delete) and a parent deletion (6
  cases; one mutation run counted 5, another 10). 2464 counted cases, 4 to 6
  minutes on a developer machine; its timeout is 30 minutes, and the
  implementation should confirm CI time.
- **Known sign-out cases, older than this change** (design.md, "Not covered (2)").
  Before the cases run, the test reads the order of the cascade triggers (`pg_trigger`
  joined to
  `pg_constraint`, delete triggers on `user`, `session` and
  `oauthClient`, ordered by name in the C collation) and derives which operations a
  sign-out may deadlock with: account deletion if the `session` cascade of `user`
  does not sort first; client deletion if its refresh and access order differs from
  the session's; route revoke, consent delete, consent narrow, update row 0 and 1
  and unstamped narrow if `session` deletes access before clearing refresh. A
  `40P01` of such a pair, whichever side is the victim, is counted and printed and
  excluded from the other assertions. On any other order nothing is excused, so CI
  neither flakes on a database with the unfavourable order nor hides a new
  deadlock elsewhere. Verified by forcing both unfavourable orders (re-creating the
  `session.userId` and `oauthRefreshToken.sessionId` constraints): 0 violations and
  15 known cases on both versions; 30 violations with the classification removed
  (16). In the creation order the count is 0.

  One further case is unverified. The refresh-family and code-replay deletes are
  in the matrix, but with the unlinked seed they cascade to no access row, so a
  delete that does cascade was never run against a sign-out, and the
  classification does not excuse it. If the implementation links the seed, expect
  such a pair in the same class and extend the list only on that evidence.

Other tests:

- L2: a rolled-back revocation leaves the record unchanged and a waiting code
  insert succeeds.
- L3: two code inserts of one pair do not wait on each other.
- L4: a code insert waits behind an uncommitted change that holds no consent row
  of its own, then stores nothing (guards the record `FOR SHARE`).
- L5: a consent update waits behind an uncommitted change to another row of the
  same pair, then writes nothing (guards the record lock in the consent trigger).
- L6: the real connections route waits behind an uncommitted first consent and
  removes it (guards the route's pair lock).
- L7: with a consent update held by a statement trigger between its check and its
  own record, another change of the pair waits and is not overwritten (guards the
  row lock in the consent trigger).
- L8 (2): duplicated rows; a third session holds one row (each in turn); a code
  insert queues, then the route; both finish, no `40P01`.
- L9: while another transaction holds the pair lock, a code insert waits and has
  locked no consent row (`FOR UPDATE NOWAIT` on both succeeds).
- L10 (2), L11: L8 and L9 for a refresh token insert.

A stress script (random mix on three users and three clients, with
`track_commit_timestamp`, checking that no effective write follows an invisible
committed change) is review evidence, not a CI test. It asserts no stale write,
duplicate or orphan, and exits non-zero on any deadlock. On PostgreSQL 16 or 17 a
rare deadlock of an account or client deletion with a code insert, a token insert
or a revocation is the race of design.md ("Not covered (3)"; the application mix
hit it on 16 only, the mechanism was reproduced on 16.16 and 17.12), to be
reported with both statements from the server log; any other deadlock on this
schema is a finding. The L tests assert no deadlock for their two-transaction
cases, which that race cannot reach: it needs a third concurrent locker of the
parent row.

### `tests/oauth-fence-migration.test.mjs`

- M1: backfill, stored codes and grants unchanged, unstamped code rejected,
  stamped code accepted, `public` and `academy_readonly` have no privilege on the
  new table, cleanup on user deletion.
- M2: `down` restores the previous schema (including the replaced #656 function
  definitions) with rows present; `up` again; the old migrations directory boots on
  the new schema and cannot run `down`.
- M3 (3): a held writer of `oauthConsent`, `user` or `oauthClient` makes `up` fail
  on `lock_timeout`, nothing changed.
- M4 (4): `up` and `down` against an open account deletion and against a
  transaction that reads and then writes `user`: no deadlock for the application.

### Mutations (each must turn a test red)

Observed on the final prototype SQL and test files. Every mutation, R02 included,
ran the four new test files (behaviour, flag-off, migration, locks with the
matrix). "F" is the behaviour file, with failing tests per id; "L" the lock file;
"M" the migration file; "off" the flag-off file. M00, the control, ran on both
versions with nothing red (68, 1, 9 and 13 tests; matrix 2464 cases, 0
violations). Each other mutation ran on one version unless two are listed.

| Id | PG | Guard removed or broken | Turns red |
|---|---|---|---|
| M01 | 17 | consent staleness check | F 12 (F1 9, F3, F4, F9); L1, L5 |
| M02 | 16 | code staleness check | F 28 (F1 12, F2 10, F10 2, F14, F15, F21, F23); L4 |
| M03 | 17 | an update records no change | F 14 (F1 8, F2 4, F15, F23); L1, L5, L7 |
| M04 | 17 | consent delete records no change | F 4 (F1 3, F2) |
| M05 | 17 | route records no change | F4 |
| M06 | 16 | route and matrix model take no pair lock | L1, L6 |
| M06r | 16 | real route takes no pair lock | L6 |
| M07 | 17 | consent insert takes no pair lock | L1 (survived revocation, `40P01`), L6 |
| M08 | 17 | code insert has no own-change exemption | F 65 |
| M09 | 16 | an insert records no change | F9; L1 (duplicate consent) |
| M10 | 16 | no backfill | M1 |
| M11 | 17 | callback not captured | F10 callback |
| M12 | 17 | continue not captured | F10 continue |
| M13 | 16 | unstamped additions allowed | F15 (2) |
| M14 | 16 | unstamped removal records no change | F 2 (F15, F23); L5 |
| M15 | 17 | no cleanup on account deletion | F11; M1; L1 |
| M16 | 17 | no 503 on capture failure | F12 |
| M17 | 16 | hook lets an unstamped code through | F12 |
| M18 | 16 | code insert locks the record before the consent | F 4; L1 (`40P01`) |
| M19 | 17 | code insert reads the record without a lock | L4 |
| M20 | 17 | consent trigger reads the record without a lock | L7 |
| M21 | 16 | code insert takes no consent lock before the record | L1 (`40P01`) |
| M22 | 16 | a record is created for deleted parents | F11; M1; L1 |
| M23 | 17 | pair lock takes no parent locks | L1 (`40P01`) |
| M24 | 17 | code insert takes no shared pair lock itself | L1 (`40P01` with route), L8 (2), L9 |
| M25 | 16 | coverage check (token inserts) takes no shared pair lock | L11 |
| M26 | 16 | previous revision: no shared pair lock, code insert `ORDER BY id` | L1 (`40P01`, duplicated), L8, L9, L11 |
| M27 | 17 | shared pair lock taken exclusive | L3 |
| M28 | 16 | unstamped change recorded in the BEFORE trigger | L1 (`40P01`, duplicated) |
| M29 | 16 | foreign cluster not recognised | F21 |
| M30 | 17 | hook changes other verification rows | F18 |
| M31 | 17 | capture with the flag off | off |
| M32 | 16 | sign-in not captured | F22 |
| M33 | 16 | pair change allowed | F15 |
| M34 | 17 | unstamped non-array values allowed | F15 |
| M35 | 17 | unstamped claims widening allowed | F15 |
| M36 | 16 | unstamped `referenceId` change allowed | F15 |
| M37 | 16 | unstamped resources widening allowed | F15 (2) |
| M38 | 17 | stamp column not cleared | F14, F15 (3); L1, L5 |
| M39 | 17 | unreadable code stamp not caught, value echoed | F20 |
| M40 | 16 | authorize not captured | F 17 (F2 6, F13 4, F11 2, F14, F15, F19, F21, F23) |
| M41 | 17 | consent not captured | F 66 |
| M42 | 16 | `down` upgrades its locks | M4 (2) |
| M43 | 16, 17 | new table left with default privileges | M1 |
| M44 | 17 | unstamped scopes subset check removed | F15 |
| M45 | 16 | an unfenced change is skipped for a record of another cluster with this transaction id | F23 |
| R02 | 16, 17 | robustness check, not a guard: the code insert locks rows in id order, against the physical order, pair lock kept | L1 only, and only for the two bare statements without a pair lock (unstamped narrow, consent delete); L8-L11 and every pair with the route stay green |

M43 first survived: no default privileges exist in a test database. M1 now grants
them before migrating, and M43 turns it red on both versions.

Guards with no mutation of their own: the capture happening at request entry
rather than at the write (F2 "held before the session read" would be the detector,
not demonstrated by a mutation), and the path and splice checks of
`stampCodeValue`. The implementation should add them or state why not.

### Existing tests to adapt

- Raw fixture writes of `oauthConsent` and of code rows gain a stamp
  (`tests/helpers/oauth-fence-stamp.mjs`): `account-connections`,
  `oauth-revocation-held`, `oauth-revocation-locks`, `oauth-migration`,
  `academy-mcp-auth-bearer`, `academy-mcp-progress`.
- R12d and R12f now assert the `server_error` redirect and no code; R12f is
  inverted.
- #656 R21 "moving a consent revokes the old pair" is inverted: the move is
  rejected (stamped and unstamped), and the old pair's consent, tokens, ledger and
  pending code are unchanged.
- `oauth-migration` (one more `down`, new column and table in the schema
  comparisons, fence plugin in the adapter round trip), `oauth-migration-boot`
  (new migration name; T17 removes three files),
  `auth-options-fingerprint` T12 (new plugin and hook).
- Everything else passes unchanged, including GitHub and ZITADEL sign-in, #656
  exchange and refresh holds, and R22.

## Rollback

- Before merge: close the PR. Nothing has been deployed.
- After a deploy (separate owner decision), in this order:
  1. set `ACADEMY_MCP_AUTH` off;
  2. observe it off on every pod;
  3. redeploy the previous tag and leave the schema. The flag stays off while any
     earlier image serves. A concurrent first-time consent can survive a revocation
     if the flag is on with mixed images, and an earlier image cannot add a consent
     or a code at all.
- A revert of the code keeps `migrations/1755400000000_oauth-request-fence.mjs`;
  without it the next new migration fails at boot.
- Remove the schema only if needed, by running `down` once from an image that has
  the migration, with no pod of that image serving or restarting. The previous
  image cannot run it.
- Restore: design.md, "Restore".
