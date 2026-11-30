# Tasks: issue-661-w1b-r12f-fence-in-flight-authorize-conse

Preconditions: implementation starts only after a fresh, digest-bound owner
approval of this proposal. Work on a branch (not starting with `_`), use
conventional commits, open a PR with a merge commit, and never commit to `main`.
No OAuth activation, release, tag or production change is part of these tasks.

- [ ] 1. Add migration `migrations/1755400000000_oauth-request-fence.mjs` (`up`):
  `SET LOCAL lock_timeout = '5s'`, then `LOCK TABLE "oauthConsent" IN SHARE ROW
  EXCLUSIVE MODE`. Create `academy_oauth_pair_fence` (PK `("userId","clientId")`,
  `revoked_xid xid8` null, no FKs) and backfill one row per distinct consent pair.
  Add `academy_oauth_bump_pair`, `academy_oauth_consent_fenced` (AFTER INSERT and
  AFTER UPDATE OF `"userId"`,`"clientId"` on `oauthConsent`) and
  `academy_oauth_pair_fence_gc` (AFTER DELETE on `user` and `oauthClient`).
  `CREATE OR REPLACE` `academy_oauth_consent_deleted` to bump first, and
  `academy_oauth_consent_narrowed` to bump only on a pair change.
  `CREATE OR REPLACE` `academy_oauth_register_code`: parse `academy_fence` inside
  the existing exception block, then take FOR SHARE on the fence row after
  `academy_oauth_lock_consent`, and refuse with P0001 when the row is missing,
  the stamp is missing or unreadable, or
  `NOT pg_visible_in_snapshot(revoked_xid, snap)`. Every function keeps
  `SET search_path = public, pg_temp`. REVOKE from `public` and `academy_readonly`.
  Update the lock-order comment to: user, client, consent, pair fence, ledger,
  refresh, access, code.
  — DoD: migration applies on Postgres 16 and 17 throwaway DBs. A backfill row
  exists for every consent pair. A non-code `verification` insert is unaffected.
- [ ] 2. Write `down` for the same migration (depends on 1): restore the three #656
  function bodies verbatim from `1755300000000_oauth-revocation.mjs`, then drop
  the new triggers, functions and table, all under the same `lock_timeout`.
  — DoD: up, down, up round-trips. After `down`, `pg_get_functiondef` of the three
  functions equals the #656 definitions.
- [ ] 3. Add the pure module `server/academy/oauth-fence.mjs` with
  `needsFenceSnapshot`, `isAuthorizationCodeRow` (the same regex and prefix as the
  trigger's `WHEN`) and `stampFence` (a validated string splice, no JSON
  round-trip). It has no I/O and no better-auth import.
  — DoD: unit tests cover path matching, non-code rows, malformed snapshots,
  values not ending in `}`, and byte-identity of everything before the splice.
- [ ] 4. Wire up `server/auth.mjs` (depends on 3). Add `oauthFenceScope`
  (AsyncLocalStorage). In `handleAuthRequest`, after both path rewrites, capture
  `pg_current_snapshot()::text` via `authPool` only when `mcpAuth.config` is set
  and the path needs it; on a query error, run with no snapshot and log only the
  SQLSTATE. Add `databaseHooks.verification.create.before` only when
  `mcpAuth.config` is set: leave non-code rows unchanged, throw on a code row
  with no snapshot, stamp otherwise. Do not touch `githubSignInScope`, the GitHub,
  Google or ZITADEL hooks, or `MCP_AUTH_INVARIANTS`.
  — DoD: `tests/fixtures/auth-options-fingerprint.json` (flag off) is unchanged.
  `auth-options-fingerprint-mcp-auth-on.json` is regenerated with
  `scripts/gen-auth-fixtures.mjs`, and its diff shows only the new verification
  hook.
- [ ] 5. Add tests (depends on 1-4); see the Tests section. — DoD: all new tests
  fail on current main (`f528d1f`) where noted, and pass with the change.
- [ ] 6. Update docs (depends on 1-4). Record in the migration header the
  provider facts and line numbers cited in design.md (authorize-BNRNu0Vn.mjs
  :205-299, :7619-7667, :8707-8956, :556-564) and the better-auth hook facts
  (internal-adapter.mjs:781-789, with-hooks.mjs:7-23). Add a short R12f section
  to `docs/` next to the #656 revocation notes. — DoD: docs reviewed in the
  same PR.
- [ ] 7. Review (depends on 5, 6): open the PR. Get `claude-review.yml` with no
  unaddressed P1/P2, plus one independent SQL and security review (agent or
  human) pinned to the head SHA, covering the interleavings, the lock order and
  the residuals R1-R5. — DoD: both reviews are recorded on the PR. Stop at
  review: no merge, release or activation without a separate owner decision.

## Tests

All tests run against throwaway databases (`tests/helpers/oauth-db.mjs`) with
synthetic users and clients (`tests/helpers/mcp-oauth-flow.mjs`). They are
deterministic through `tests/helpers/oauth-hold.mjs`, which pauses a named
statement before it is sent, and the `test_hold` advisory-lock trigger from
`tests/oauth-revocation-locks.test.mjs`. Every wait is bounded.

- [ ] T1. **R12f authorize, stale.** For each hold point (after the snapshot
  capture, before the session read, before the `oauthConsent` read, before the
  `verification` insert) and each action (revoke then full re-consent; revoke
  only; revoke then narrower consent; account deletion; client deletion): no code
  row, no ledger row, and a 500 with an empty body. The first two actions with
  full re-consent **fail on current main** (the code is issued).
- [ ] T2. **R12f consent submission, stale.** `POST /oauth2/consent` held before
  its `findConsent`, before its consent update or insert, before the second
  consent read, and before the code insert, with the same actions as T1: no code,
  no ledger row. Assert explicitly that a recreated consent row may exist
  (residual R1 is documented by the test, not hidden).
- [ ] T3. **R12f continue and callback paths.** A code issued through
  `/oauth2/continue` and through the post-sign-in hook on a `/callback/:id` path
  (a fake GitHub provider, or `tests/helpers/fake-zitadel.mjs`) is stamped. With a
  revocation interleaved, it is refused.
- [ ] T4. **Fresh grant success.** After a revoke commits, a new authorize, and a
  new consent submission (including one that narrows scopes), each get a code
  that exchanges to tokens. A pair that was never revoked behaves exactly as
  before. `/mcp/me` answers 200 with the new token.
- [ ] T5. **Fail-closed.** (a) The capture query is forced to fail: ordinary
  GitHub, Google and ZITADEL sign-in still succeed; an authorize answers 500 with
  no code. (b) A direct `verification` insert of a code-shaped row with no
  `academy_fence`, a malformed one, or a missing fence row is rejected, and the
  value is not echoed in the error. (c) Non-code `verification` rows (social
  sign-in state) are stored byte-identically.
- [ ] T6. **Isolation.** A revocation for (user A, client 1) does not refuse codes
  for (A, 2) or (B, 1) issued concurrently.
- [ ] T7. **Lock order and deadlocks (R22f).** Hold each of these after it took
  its locks: a code insert held after its fence FOR SHARE; a revocation held
  after its fence UPDATE; account deletion; client deletion; sign-out; family
  delete; code-replay delete. Run each counterpart and assert that it is seen
  waiting (via `pg_locks`) and then completes. Assert no 40P01 in either
  direction, and that a revocation never fails.
- [ ] T8. **Failure rollback.** A revocation whose transaction is forced to fail
  after the fence UPDATE (via a `test_hold`-style trigger raising) leaves
  `revoked_xid` unchanged and a held authorize accepted. A migration forced past
  `lock_timeout` leaves the #656 schema unchanged.
- [ ] T9. **Migration.** up on an empty DB; up with existing consents (backfill
  correct); up, down, up; after down, the R12/R22 #656 tests still pass. Codes
  stored before up stay exchangeable after up.
- [ ] T10. **Preserved behaviour.** The full existing suites pass unchanged:
  `oauth-revocation-*.test.mjs`, `account-connections*.test.mjs`,
  `academy-mcp-auth-*.test.mjs`, `github-signin.test.mjs`,
  `zitadel-signin.test.mjs`, `auth-options-fingerprint.test.mjs` (flag-off
  fixture byte-identical). `offline_access` refresh survives ordinary sign-out,
  and revoke stays idempotent (204 on repeat).
- [ ] T11. **Bounded contention.** N concurrent code inserts for one pair complete
  without waiting on each other. A code insert waits on a same-pair revocation
  only, and for no longer than that revocation's transaction.

## Rollback

- Before merge: close the PR. Nothing has been deployed.
- After a deploy (only after a separate owner decision): redeploy the previous
  tag through `mctl_deploy_service` (`action=deploy`). The new triggers stay and
  refuse every new code, because old pods do not stamp. That is fail-closed and
  issues nothing, and with the flag off it changes nothing. Then run
  `node scripts/migrate.mjs down` once for `1755400000000`. It restores the #656
  functions verbatim and drops the fence table. Codes carrying an
  `academy_fence` member stay readable by the provider (`.passthrough()`) and by
  the #656 trigger.
- Order matters: never run `down` while a new-code pod still serves with the flag
  on. Roll the application back first, then the schema.
