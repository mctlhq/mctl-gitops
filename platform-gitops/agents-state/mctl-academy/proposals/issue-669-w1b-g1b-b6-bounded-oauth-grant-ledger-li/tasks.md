# Tasks: issue-669-w1b-g1b-b6-bounded-oauth-grant-ledger-li

Do not start any task without a fresh, digest-bound approval of this proposal
and an independent review. Use synthetic data only. `ACADEMY_MCP` and
`ACADEMY_MCP_AUTH` stay off everywhere. Do not touch PR #667 or #668, and do not
change the #656/#663 fence SQL.

- [ ] 1. Pin the provider facts. Re-read `@better-auth/oauth-provider@1.7.29` `dist/authorize-BNRNu0Vn.mjs` (refresh expiry check :2501 before reuse check :2524; `invalidateRefreshFamily` :1795-1826; rotation :1872-1894; `codeExpiresIn` default :7367/:8932; `refreshTokenReuseInterval` default :7371; consume :2398) and `better-auth@1.7.29` `dist/db/internal-adapter.mjs` (:19, :835-850, `consumeVerificationValue` :881+). Record them in the header of the new migration, in the style of `1755400000000_oauth-request-fence.mjs:22-41`. — DoD: the header lists each fact with file:line. A reviewer can check each one against the tarball.
- [ ] 2. Write the failing tests first: T1-T5 and T11 below, against current main. (depends on 1) — DoD: the suites run in CI. T1-T3 fail on main because nothing deletes dead rows. The naive-sweep arm of T6-T10 demonstrably breaks an invariant. The failures are recorded in the PR description.
- [ ] 3. Migration `migrations/1755600000000_oauth-ledger-lifecycle.mjs`: `SET LOCAL lock_timeout = '5s'`, then the indexes `oauthAccessToken("expiresAt")`, `oauthRefreshToken("expiresAt")` and `academy_oauth_grant("createdAt")`. Add `academy_oauth_sweep_candidates(interval, interval, int)` and `academy_oauth_sweep_pair(text, text, interval, interval, int)` as specified in design.md section 2: argument guard, `NOWAIT` parents, `pg_try_advisory_xact_lock(1755400000, hashtext(user||chr(1)||client))`, `FOR UPDATE SKIP LOCKED` in the documented lock order, deletes limited to locked rows with the `NOT EXISTS` guards. `REVOKE ALL ... FROM public`. `down` drops exactly these objects. (depends on 1) — DoD: up, down, up passes. No existing function body changes (asserted by T12). The migration modifies no row.
- [ ] 4. Runner `server/academy/oauth-ledger-sweep.mjs`: frozen constants (`GRANT_MIN_AGE` 1 day, `TOKEN_GRACE` 1 hour, `PAIRS_PER_RUN` 100, `ROWS_PER_PAIR` 500, `SWEEP_INTERVAL` 15 min with jitter, `statement_timeout` 5 s); `runLedgerSweep({ pool, limits })` with the session-level run lease `pg_try_advisory_lock(1755500000, 0)`, one transaction per pair, and the error mapping (`55P03` to busy; `40P01`/`40001`/`57014` to errors and continue; anything else ends the run); one count-only log line; `startLedgerSweep({ pool, config })` that returns `undefined` with no timer when `config` is undefined. (depends on 3) — DoD: the unit tests T13 and T14 pass. The log line contains no id (asserted).
- [ ] 5. Wire the runner in `server/app.mjs`: call `startLedgerSweep({ pool: authPool, config: mcpAuthConfig })` once after `initDb()` (:95), inside the existing `mcpAuthConfig` gate. Use an unref'd timer, so test processes and shutdown are not held open. (depends on 4) — DoD: flag-off suites unchanged and green. `tests/academy-mcp-auth-wiring.test.mjs` is extended to assert one timer with the flag on and none with it off.
- [ ] 6. Operator script `scripts/oauth-ledger-sweep.mjs`: dry run by default, printing candidate counts per class; `--apply` runs one bounded `runLedgerSweep`; it prints no ids. (depends on 4) — DoD: tested against a throwaway database. Its usage text says that production use needs separate approval.
- [ ] 7. Growth and retention measurement `tests/stress/oauth-ledger-growth.mjs` (manual, like `tests/stress/oauth-fence-stress.mjs`). Synthetic scenarios with backdated timestamps: N abandoned authorizes; N exchanges without `offline_access`; N active chains rotating every r seconds over a simulated 35 days; N replay-invalidated families; N signed-out `offline_access` chains. It reports row counts, `pg_total_relation_size` and the sweep duration per run, with no sweep and with the sweep, on PostgreSQL 16 and 17. (depends on 4) — DoD: the results table is committed in the "Ledger lifecycle" doc section with the exact parameters and PostgreSQL versions. Steady state matches the formulas in design.md within the measured tolerance.
- [ ] 8. Documentation: a "Ledger lifecycle" section in `docs/mcp-oauth-request-fence.md` covering the retention table, the never-wait rule, the constants, the log line, the operator script, the #666 cross-reference and the residual risks. (depends on 3-7) — DoD: the section exists. The "Rules for writers" list gains the rule "cleanup only through `academy_oauth_sweep_pair`; never a bare `DELETE` on the ledger".
- [ ] 9. CI: add a job (or matrix arm) that runs the OAuth database suites (`tests/oauth-*.test.mjs` plus the new sweep suites) against `postgres:16-alpine`, next to the existing `postgres:17-alpine` server job (`.github/workflows/ci.yml:127,201`). (depends on 2) — DoD: both arms green. `createThrowawayDb` throws under CI rather than skipping (`tests/helpers/oauth-db.mjs:24-27`).
- [ ] 10. Independent review through `claude-review.yml`, with no unaddressed P1/P2, plus the human CODEOWNER approval. (depends on 1-9) — DoD: the review is recorded. No release, deploy, flag change or production run is part of this task.

## Tests

All tests use synthetic users, clients and sessions on throwaway databases
(`tests/helpers/oauth-db.mjs`), with backdated `createdAt`/`expiresAt` where
needed. They run on PostgreSQL 16 and 17. Interleavings use the `test_hold()`
trigger technique (`tests/oauth-fence-locks.test.mjs:38-46`) and assert on
`pg_locks`/`pg_stat_activity` that the sweep backend never shows
`wait_event_type = 'Lock'`.

New file `tests/oauth-ledger-sweep.test.mjs` (retention):

- [ ] T1. Abandoned authorize: a ledger row older than `GRANT_MIN_AGE`, with its code row expired or already removed, is deleted together with the code row. The same row at `GRANT_MIN_AGE` minus 1 minute is kept. (Red on main.)
- [ ] T2. Expired access rows older than grace are deleted. An access row expired by less than grace, and an unexpired one, are kept. (Red on main.)
- [ ] T3. A chain with 50 rotated rows: the unexpired rotated rows, the head, its access row and its ledger row are kept. After the rotated rows expire (backdated), they are deleted and the head and ledger row stay. With the head expired too, everything goes, and the ledger row goes once it is past `GRANT_MIN_AGE`. (Red on main.)
- [ ] T4. A replay-invalidated family (refresh rows deleted by `invalidateRefreshFamily`): the orphan ledger rows are deleted once past `GRANT_MIN_AGE`.
- [ ] T5. Bounds: with 3 × `ROWS_PER_PAIR` dead rows in one pair and 2 × `PAIRS_PER_RUN` candidate pairs, one run deletes at most `ROWS_PER_PAIR` per table per pair and touches at most `PAIRS_PER_RUN` pairs. Repeated runs converge to zero dead rows. `oauthConsent` and `academy_oauth_pair_fence` are byte-identical before and after.

New file `tests/oauth-ledger-sweep-locks.test.mjs` (deterministic interleavings; each is run against the proposed function and against the in-file naive reference sweep, which must fail at least one assertion):

- [ ] T6. Sweep vs exchange: hold the exchange after the code is consumed and before the token insert, and run the sweep. The ledger row is kept, and the released insert issues tokens. Second variant: hold the token insert inside its BEFORE trigger after it has taken the shared pair lock. The sweep returns `busy` at once, and nothing is deleted.
- [ ] T7. Sweep vs rotation: hold between the `revoked` update and the new refresh insert. The sweep deletes nothing from the chain, and the rotation completes. The old token replayed afterwards still invalidates the family.
- [ ] T8. Sweep vs revocation: in both orders (the revocation holding its exclusive pair lock at each statement boundary, and the sweep holding mid-function), both complete with no `40P01` or `55P03` reported to the revocation route. Nothing of the pair survives the revocation.
- [ ] T9. Sweep vs sign-out, account deletion and client deletion: another session holds `FOR UPDATE` on every token, ledger and code row of the pair (and, separately, a sign-out held mid-cascade). The sweep returns within its statement timeout, never waiting on a lock, and the held operation then completes with no `40P01`. This is the #666 non-participation proof, and it must not modify #666's own reproduction.
- [ ] T10. Two concurrent runs (two pods): the run lease lets exactly one proceed. With the lease bypassed, two `academy_oauth_sweep_pair` calls on the same pair produce the same final rows as one call, with no error.

Other:

- [ ] T11. Flag off: `startLedgerSweep` with `config` undefined creates no timer and issues no query (counting pool stub). The existing flag-off suites are unchanged.
- [ ] T12. Migration: up, down, up on a fresh database and on one holding synthetic rows. Down leaves `academy_oauth_lock_pair`, `academy_oauth_revoke_pair`, `academy_oauth_register_code`, `academy_oauth_token_requires_grant` and `academy_oauth_lock_consent` byte-identical (compared through `pg_get_functiondef`). `public` and `academy_readonly` have no `EXECUTE` on the new functions. The argument guard raises for a min age below 1 hour, a negative grace and a row limit of 0.
- [ ] T13. Runner unit tests: the error mapping (`55P03` to busy, `40P01` to errors and continue, others end the run), lease release on throw, no overlapping runs, jitter within bounds, and the log line matching `^\[oauth-sweep\] (\w+=\d+ ?)+$`.
- [ ] T14. Constants: `GRANT_MIN_AGE > 600 s + TOKEN_GRACE`, `TOKEN_GRACE >= 0`, and the frozen object cannot be mutated.

## Rollback

- **Code rollback.** Deploy the earlier image. The new functions and indexes
  are unused by earlier images, so the flag can stay as it is, and both flags
  are off anyway. Every later image must keep
  `migrations/1755600000000_oauth-ledger-lifecycle.mjs`. Without it, the next
  new migration fails at boot (same rule as
  `docs/mcp-oauth-request-fence.md:98-100`).
- **Stopping the sweep only.** It runs only while `ACADEMY_MCP_AUTH=on`. Setting
  the flag off (the fence document's activation and rollback rule) stops it.
  No separate kill switch is added.
- **Schema removal (optional, separate).** Run `down` once from an image that
  has the migration, with no pod of that image serving or restarting. It drops
  the two functions and three indexes and touches no row.
- **Data.** Deleted rows are, by the retention rules, rows that can no longer
  authorize anything, so there is nothing to restore. In a test environment, a
  bad deletion is detected by T1-T10, and the throwaway database is dropped.

## Amendment 2026-12-02 (independent review)

- [ ] 11. Apply design.md "Amendment 2026-12-02": migration at `1755600000000` or the next
  free timestamp (never `1755500000000`, which belongs to #667); the duplicate/out-of-order
  prefix test; the pair-key equivalence test; the direct-connection note in the fence
  document. (depends on 3, 4) — DoD: each test is red when its rule is broken.
- [ ] 12. The PR description lists the release prerequisites from design.md amendment item 2
  and states that no release, deploy, production migration or production run is authorized.
  The migration must not be merged ahead of the #667 migration.
