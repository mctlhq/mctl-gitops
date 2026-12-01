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
- [ ] 5. Tests below (depends on 1-4). New files are added to `test:server`.
  — DoD: green on PostgreSQL 16 and 17; each mutation in the table turns at least
  one named test red, recorded on the PR; the behaviour tests are shown red on
  `f528d1f`.
- [ ] 6. Adapt existing tests without dropping assertions (depends on 1-4); list
  below.
- [ ] 7. Docs (depends on 1-4): a short note next to the #656 revocation notes
  covering the definitions, D1-D3, the activation rule and the rollback order;
  check `PRIVACY.md` for the new table. Record for the consent UI task that it
  must block double submission and handle both the consent-page redirect and
  `error=server_error`.
- [ ] 8. Review (depends on 5-7): `claude-review.yml` with no unaddressed P1/P2,
  plus an independent SQL and security review pinned to the head SHA, covering the
  soundness argument, lock order, residuals and D1-D3. Stop at review: no merge,
  release or activation without a separate owner decision.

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
| F11 (3) | account and client deletion against held requests; no fence row left for a deleted account | cascade handling, cleanup |
| F12 | capture fails: sign-in succeeds, no code, no consent write, 503 on consent | fail-closed capture |
| F13 (4) | fresh grants succeed after every change and exchange; narrowing submission gets its code; 12 concurrent authorizes; unchanged re-approval refuses nothing; other pairs unaffected | no false lock-out, nonce exemption, isolation |
| F14 (2) | `academyFence` stored NULL; stamp appended last; client-supplied stamp ignored | carrier |
| F15 (2) | unstamped additions and unreadable stamps rejected; unstamped removal written and refuses an in-flight request | unfenced writers |
| F16, F17 | page opened before revocation, and a replayed submission, are new requests | documents D1 |
| F18 | non-code `verification` rows byte-identical | trigger scope |
| F19 | a backfilled (empty) record behaves as never changed | backfill semantics |

To add in the implementation: a ZITADEL callback case for F10, and ordinary
GitHub, Google and ZITADEL sign-in with the capture failing.

### `tests/oauth-fence-locks.test.mjs` (concurrency)

- L1: every ordered pair of 14 operations, from a granted and an unconsented seed,
  the first held after each of its statements and at 18 trigger points, both
  stamped before either starts. Asserts no `40P01`, `55P03` or `57014`; no failed
  revocation, deletion or sign-out; nothing survives a revocation; no grant, code
  or token without its parent; no duplicate first-time consent; a narrowing is not
  re-widened. The D2 cases are counted and printed, not hidden.
- L2: a rolled-back revocation leaves the record unchanged and a waiting code
  insert succeeds.
- L3: two code inserts of one pair do not wait on each other.
- L4: a code insert waits behind an uncommitted change that holds no consent row
  of its own, then stores nothing (guards the fence `FOR SHARE`).
- L5: a consent update waits behind an uncommitted change to another row of the
  same pair (rows duplicated before the migration), then writes nothing (guards
  the fence row lock in the consent trigger).
- L6: the real connections route waits behind an uncommitted first consent and
  removes it (guards the route's pair lock).
- L7: with a consent update held by a statement trigger between its check and its
  own record, another change of the pair waits and is not overwritten (guards the
  row lock in the consent trigger).

A stress script (random mix on three users and three clients, with
`track_commit_timestamp`, checking that no effective write follows an invisible
committed change) is review evidence, not a CI test.

### `tests/oauth-fence-migration.test.mjs`

- M1: backfill, stored codes and grants unchanged, unstamped code rejected,
  stamped code accepted, cleanup on user deletion; `public` and
  `academy_readonly` have no access to the new table (add this assertion).
- M2: `down` restores the previous schema with rows present; `up` again; the old
  migrations directory boots on the new schema and cannot run `down`.
- M3 (3): a held writer of `oauthConsent`, `user` or `oauthClient` makes `up` fail
  on `lock_timeout`, nothing changed.
- M4 (4): `up` and `down` against an open account deletion and against a
  transaction that reads and then writes `user`: no deadlock for the application.

### Mutations (each must turn a test red)

Results on the final prototype. "F" is the behaviour file, "L1" the matrix. Red
counts are failing tests in the behaviour and lock files. M01-M12 and M06r ran on
PostgreSQL 17, M13-M23 on PostgreSQL 16, M10 against the migration file on
PostgreSQL 16, and M20 with L7 on both. M01-M19 and M21-M23 ran before L7 was
added.

| Id | Guard removed or broken | Turns red |
|---|---|---|
| M01 | consent staleness check | F (12), L1, L5 |
| M02 | code staleness check | F (26), L4 |
| M03 | an update records no change (only inserts do) | F (12), L1 |
| M04 | consent delete trigger records no change | F, direct-delete cases (4) |
| M05 | route records no change | F4 |
| M06 | route and matrix model take no pair lock | L1, L6 |
| M06r | real route takes no pair lock | L6 |
| M07 | consent insert takes no pair lock | L1 (revocation survived; `40P01` with account deletion), L6 |
| M08 | code insert has no own-change exemption | F (61) |
| M09 | an insert records no change (only updates do) | F9, L1 (duplicate consent) |
| M10 | no backfill | migration test M1 |
| M11 | callback path not captured | F10 callback |
| M12 | continue path not captured | F10 continue |
| M13 | unstamped additions allowed | F15 |
| M14 | unstamped removal records no change | F15, L5 |
| M15 | no cleanup on account deletion | F11, L1 |
| M16 | no 503 on capture failure | F12 |
| M17 | hook lets an unstamped code through | F12 |
| M18 | code insert locks the fence before the consent | F (4), L1 (`40P01`) |
| M19 | code insert reads the fence without a lock | L4 |
| M20 | consent trigger reads the fence without a lock | L7 |
| M21 | code insert takes no consent lock | L1 (`40P01`) |
| M22 | a record is created for deleted parents | F11, L1 |
| M23 | pair lock takes no parent locks | L1 (`40P01`, account and client deletion) |

L4 to L7 were added because earlier runs left guards uncovered: M19 and M20
turned nothing red, and the route's own pair lock was covered only through the
matrix's copy of its statements. M20 also survived L4 to L6, because `ON CONFLICT DO
NOTHING` already waits for a change that is uncommitted when it runs; the row lock
covers a change that arrives between the check and the request's own record, which
only L7 forces). An earlier own-change exemption in the consent trigger survived
its removal in every test, was unreachable, and was removed.

The weaker upgrade lock in `down` is covered by migration test M4: its two
`down` cases failed with `40P01` on both versions before the fix. Not mutated: the capture happening at
request entry, `needsFence` for `/oauth2/authorize`, `/oauth2/consent` and
`/sign-in/*`, `stampCodeValue`, the clearing of `academyFence`, and the
`referenceId`, resources and claims comparisons. The implementation should add
mutations for these or state why not.

### Existing tests to adapt

- Raw fixture writes of `oauthConsent` and of code rows gain a stamp
  (`tests/helpers/oauth-fence-stamp.mjs`): `account-connections`,
  `oauth-revocation-held`, `oauth-revocation-locks`, `oauth-migration`,
  `academy-mcp-auth-bearer`, `academy-mcp-progress`.
- R12d and R12f now assert the `server_error` redirect and no code; R12f is
  inverted.
- `oauth-migration` (one more `down`, new column and table in the schema
  comparisons, fence plugin in the adapter round trip), `oauth-migration-boot`
  (new migration name; T17 removes three files),
  `auth-options-fingerprint` T12 (new plugin and hook).
- Everything else passes unchanged, including GitHub and ZITADEL sign-in, #656
  exchange and refresh holds, and R22.

## Rollback

- Before merge: close the PR. Nothing has been deployed.
- After a deploy (separate owner decision): redeploy the previous tag; leave the
  schema. With the flag on, that image can no longer add a consent or a code.
- Remove the schema only if needed, by running `down` once from the **new** image,
  with no new-image pod serving or restarting. The previous image cannot run it.
