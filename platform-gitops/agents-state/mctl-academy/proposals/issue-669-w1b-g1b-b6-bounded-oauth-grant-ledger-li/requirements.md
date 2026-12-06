# Bounded OAuth grant ledger lifecycle: a non-blocking sweep of dead grants, codes and tokens (G1b-B6)

## Context

Issue #669 (child of epic #634 G1b-B6 and #637) asks for a bounded, safe cleanup
of the MCP OAuth grant ledger before any real grant exists. Today, on main
`b6d28de209fdd5dac9c97779b6e2e2c63612d13c`, nothing ever removes an
`academy_oauth_grant` row except a revocation, a consent deletion or narrowing,
or an account or client deletion
(`migrations/1755300000000_oauth-revocation.mjs:45-52,122-139`). Every
abandoned authorize leaves a ledger row behind after better-auth's own sweep
removes its expired code row. Every refresh rotation also keeps the rotated
refresh row (marked `revoked`/`rotatedAt`) and its expired access row
indefinitely (provider `createRefreshToken`, authorize-BNRNu0Vn.mjs:1872-1894).
With a 900 s access TTL and rotation on every use
(`server/academy/mcp-auth.mjs:46-48`), an active family keeps growing by two
rows per refresh for as long as it lives. The accepted #656 design recorded
the need for this and the rule that passed review: delete a ledger row older
than one day that no live refresh row, access row or code names
(gitops `agents-state/mctl-academy/proposals/issue-656-.../design.md:428-430`).

The cleanup must not delete a live refresh chain. It must not race a code
exchange, a refresh rotation or a revocation. It must not add a new deadlock
participant to the cases recorded in `docs/mcp-oauth-request-fence.md:129-148`
and in #666. It must also leave flags-off behaviour unchanged. This proposal
specifies a database sweep function that never waits on a lock it could
deadlock on, the bounded scheduling around it, deterministic interleaving
tests, synthetic growth measurements, and the migration and rollback plan.
Building it needs a separate, digest-bound approval. Nothing here enables
`ACADEMY_MCP` or `ACADEMY_MCP_AUTH`.

## User stories

- AS the platform owner I WANT the OAuth ledger and token tables to hold only rows that can still matter SO THAT storage and retained token hashes stay bounded before real grants exist.
- AS a learner with a connected MCP app I WANT my live refresh chain never to be removed by maintenance SO THAT my connection keeps working until I revoke it or it expires.
- AS a security reviewer I WANT refresh-token reuse detection preserved for as long as a rotated token could still be accepted SO THAT cleanup does not weaken theft detection.
- AS an operator I WANT the sweep to be impossible to deadlock and to report only counts SO THAT it cannot fail sign-out, revocation or account deletion and cannot leak identifiers into logs.

## Acceptance criteria (EARS)

Definitions used below: *grace* = `TOKEN_GRACE` (proposed 1 hour). *Min age*
= `GRANT_MIN_AGE` (proposed 1 day, and never below 1 hour, which is more than
the provider's 600 s `codeExpiresIn`, authorize-BNRNu0Vn.mjs:7367,8932). A
*live refresh chain* is a refresh row whose `expiresAt` is in the future.

Safety invariants

- WHILE a refresh row's `expiresAt` is not more than *grace* in the past THE SYSTEM SHALL NOT delete that refresh row, any ledger row its `authorizationCodeId` names, or any access row that references it through `refreshId`.
- WHILE an access row's `expiresAt` is not more than *grace* in the past THE SYSTEM SHALL NOT delete that access row or the ledger row its `authorizationCodeId` names.
- WHILE a `verification` row whose `identifier` equals a ledger `code_id` has an `expiresAt` that is not more than *grace* in the past THE SYSTEM SHALL NOT delete that ledger row.
- WHILE a ledger row's `createdAt` is less than *min age* old THE SYSTEM SHALL NOT delete it.
- THE SYSTEM SHALL NOT delete or modify any `academy_oauth_pair_fence` or `oauthConsent` row during a sweep (`docs/mcp-oauth-request-fence.md:46-47`).
- THE SYSTEM SHALL NOT change the bodies of `academy_oauth_lock_pair`, `academy_oauth_lock_consent`, `academy_oauth_revoke_pair`, `academy_oauth_register_code`, `academy_oauth_token_requires_grant` or any fence trigger.

Sweep behaviour

- WHEN the sweep processes a (user, client) pair THE SYSTEM SHALL do so in its own transaction, take every lock without waiting (`NOWAIT` on the parent rows, `pg_try_advisory_xact_lock` on the pair's existing advisory key, `FOR UPDATE SKIP LOCKED` on ledger, refresh, access and code rows) in the documented order user, client, pair lock, ledger, refresh, access, code, and delete only rows it has itself locked.
- IF the pair's advisory lock, user row or client row cannot be taken at once THEN THE SYSTEM SHALL skip the pair for this run without deleting anything, and count it as `busy`.
- WHEN the sweep deletes a refresh row THE SYSTEM SHALL first have deleted, or confirmed the absence of, every access row that references it, so that no foreign-key cascade has to wait for a row lock.
- WHEN the sweep deletes a ledger row that still has an expired code row THE SYSTEM SHALL have locked that code row itself first. If the code row is locked by someone else, the sweep SHALL keep the ledger row.
- WHEN a sweep run starts THE SYSTEM SHALL bound it to at most `PAIRS_PER_RUN` pairs (proposed 100) and at most `ROWS_PER_PAIR` rows per table per pair (proposed 500).
- WHEN a sweep run ends THE SYSTEM SHALL log one line with counts only (pairs, deleted rows per table, busy, gone, errors) and SHALL NOT log a user id, client id, code id, token hash or session id.
- IF a per-pair transaction fails with `55P03` THEN THE SYSTEM SHALL roll back that pair, count it as `busy` and continue with the next pair. IF it fails with `40P01`, `40001` or `57014` THEN THE SYSTEM SHALL roll back that pair, count it as an error and continue with the next pair. Any other error SHALL end the run, and the next scheduled run SHALL try again.
- IF `academy_oauth_sweep_pair` is called with a min age below 1 hour, a negative grace, or a row limit outside 1..10000 THEN THE SYSTEM SHALL raise and delete nothing.

Concurrency guarantees (each proven by a deterministic interleaving test)

- WHEN a code exchange has consumed its code and has not yet inserted its tokens THE SYSTEM SHALL NOT delete that exchange's ledger row, and the exchange SHALL complete with tokens issued.
- WHEN a refresh rotation has marked the old row `revoked` and has not yet inserted the new row THE SYSTEM SHALL NOT delete the old row or the ledger row, and the rotation SHALL complete.
- WHEN a revocation of a pair runs at the same time as a sweep of that pair THE SYSTEM SHALL complete both without `40P01` or a lock timeout, and no token, code or ledger row of the pair SHALL survive the revocation.
- WHEN a sign-out, an account deletion or a client deletion holds row locks on the pair's token, ledger or code rows THE SYSTEM SHALL let the sweep return without waiting on those rows, and SHALL let the other operation complete without `40P01` caused by the sweep.
- WHILE two pods run the sweep at the same time THE SYSTEM SHALL produce the same final rows as one sweep, with no error.

Scheduling and flags

- WHILE `ACADEMY_MCP_AUTH` is not exactly `on` THE SYSTEM SHALL NOT start the sweep timer, and SHALL issue no sweep query.
- WHILE `ACADEMY_MCP_AUTH` is `on` THE SYSTEM SHALL run the sweep in-process every `SWEEP_INTERVAL` (proposed 15 minutes, with up to 20% random jitter) on an unref'd timer. At most one pod SHALL sweep at a time, using a session-level `pg_try_advisory_lock` run lease. Safety SHALL NOT depend on that lease.
- WHEN the migration that adds the sweep runs with the flags off THE SYSTEM SHALL only create indexes and functions, under `SET LOCAL lock_timeout = '5s'`, without reading, changing or backfilling any row.

Measurement

- WHEN the synthetic growth script runs against a throwaway database THE SYSTEM SHALL report row counts and `pg_total_relation_size` for the ledger, refresh, access and verification tables, before and after a sweep, for each scenario (abandoned authorize, exchange without `offline_access`, an active chain at a fixed rotation cadence, a replay-invalidated family, and a sign-out with `offline_access`).

## Out of scope

- Fixing the sign-out deadlock of #666 (known case 2) or the PostgreSQL row-lock race (known case 1). This proposal only proves the sweep does not take part in either.
- Any change to the request fence or revocation SQL of #656/#663, or to PR #667/#668.
- Deleting `academy_oauth_pair_fence` rows. They stay until account deletion, as the fence documentation requires.
- Enabling `ACADEMY_MCP` or `ACADEMY_MCP_AUTH`, any release, deploy, production migration, real account or real OAuth client, or a production run of the operator script.
- A Kubernetes CronJob, `pg_cron`, or any new service or gitops change.
- Shortening refresh or access token TTLs, or changing `refreshTokenReuseInterval`.
- Machine-to-machine tokens (rows with `userId` NULL). Client credentials are not offered to public clients (`MCP_AUTH_INVARIANTS.tokenEndpointAuthMethods: ["none"]`).
- Changes to `PRIVACY.md` (see Open questions).

## Open questions

- **Retention of rotated refresh rows.** The proposal keeps a rotated (revoked) refresh row until its own `expiresAt` plus grace, up to about 30 days. The provider checks expiry before reuse (authorize-BNRNu0Vn.mjs:2501 before :2524), so nothing is lost after expiry. Deleting rotated rows sooner would shrink storage and retained hashes, but a replayed stolen token would then get `invalid_grant` without invalidating the attacker's family. The owner should confirm the conservative choice.
- **Grant min age.** The proposal uses 1 day, the rule that passed in #656. Any value above the 600 s code TTL is technically safe because of the pair lock and the token-insert guard. Confirm 1 day.
- **Sweep with the flag off.** The proposal runs no sweep while `ACADEMY_MCP_AUTH` is off, which keeps flags-off behaviour unchanged. Rows left behind after a flag on-to-off rollback stay until the flag is on again, or until an operator runs the dry-run-by-default script with separate approval. Confirm this rather than an always-on sweep.
- **PRIVACY.md.** It has no row for MCP grant data (`PRIVACY.md:8-12`). The retention this sweep implements (token hashes up to refresh TTL plus 1 hour, ledger rows up to 1 day after the last token) needs a privacy statement before real use. That is a separate documentation decision.
- **Deployed state gaps.** The replica count (no `replicaCount` in `services/labs/mctl-academy/values.yaml`) and the secret-backed env (flag values) could not be observed. The design does not depend on either: it is safe with any number of pods, and the flags are off according to the issue's scope statement.
