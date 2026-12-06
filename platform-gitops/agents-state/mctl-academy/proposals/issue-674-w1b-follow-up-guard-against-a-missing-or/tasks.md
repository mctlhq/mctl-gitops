# Tasks: issue-674-w1b-follow-up-guard-against-a-missing-or

Gate: no task below starts without a separate owner decision. This issue
authorizes research only. Every task also requires PR #673 to be merged first.
`ACADEMY_MCP` and `ACADEMY_MCP_AUTH` stay off, and only synthetic data is used.

- [ ] 1. Add `server/academy/attempts-index-guard.mjs` with `ATTEMPTS_INDEX_NAME`, `ATTEMPTS_INDEX_PROBE_SQL` (expected text built with the same `format('CREATE INDEX ... ON %I.%I USING btree (user_id, question_id, attempted_at DESC, id DESC) INCLUDE (correct, domain)')` as migration `1755500000000`), the pure `classifyIndexState`, and `createAttemptsIndexGuard({ query, intervalMs = 60000, timeoutMs = 2000, log })` exposing `state()`, `probeOnce()`, `start()` and `stop()`. Initial state is `unobserved`, ticks never overlap and the timer is `unref()`ed. — DoD: an error or timeout gives `unobserved` and never `present` or `absent`; `probeOnce()` never throws; T1, T2 and T7 pass.
- [ ] 2. Add `queryAttemptsIndexState()` to `server/db.mjs`. It runs the probe SQL on `pool` with `query_timeout: timeoutMs` and throws when `pool` is null. (depends on 1) — DoD: no pool-wide or role-level `statement_timeout` is introduced; T4 and T5 pass on PostgreSQL 16 and 17.
- [ ] 3. Gate `academy_get_progress` in `server/academy/progress-tool.mjs`: add the required dep `attemptsIndexState`. After the identity and scope checks, a state other than `present` logs the fixed line `[mcp] academy_get_progress: progress_unavailable (attempts_index_not_present)` and returns `typedError("progress_unavailable")` without calling the reader. (depends on 1) — DoD: T2 and T3 pass; with `present`, outputs are byte-identical to #673.
- [ ] 4. Forward `attemptsIndexState` through `mountPersonalMcp` in `server/academy/mcp-me.mjs`. It is required when `registerTools` is not overridden, and a missing value throws, as for the catalogue and reader. `createPersonalMcpRouter`, bearer, rate limits and every OAuth, fence, consent, revocation and ledger file stay untouched. (depends on 3) — DoD: `git diff` touches only `mountPersonalMcp`'s deps handling in that file; T8 passes.
- [ ] 5. Wire the guard in `server/app.mjs`: only when `mcpAuthConfig` is set, create the guard with `queryAttemptsIndexState`, `await probeOnce()`, then `start()`, and pass `guard.state` to `mountPersonalMcp`. `/healthz`, `/livez` and `/readyz` are unchanged, and boot never fails on index state. (depends on 2, 4) — DoD: T9 and T10 pass.
- [ ] 6. Log contract: emit `{"level":"error","msg":"attempts_index_state","index":"attempts_user_question_latest_idx","state":...}` (`warn` plus `reason` for `unobserved`; `valid`, `ready` and `live` for `invalid`) on every non-`present` probe, and once on transition to `present`. The field order is fixed. (part of 1) — DoD: T6 passes; the line contains no user id, request data or error text.
- [ ] 7. Register the new test files in `package.json` `test:server`. — DoD: `bun run test:server` runs them; PostgreSQL tests skip only when Docker is unavailable, the way `tests/readyz-live.test.mjs` does.
- [ ] 8. Docs: add a "Guard and detection" section to `docs/attempts-progress-read.md` covering the states, the fail-closed behaviour, the log line, the alert names and the operator runbook (rebuild with `CREATE INDEX CONCURRENTLY` using the exact definition, check `indisvalid`, then wait for one probe interval). State that no `statement_timeout` substitutes for the index. (depends on 5) — DoD: the doc matches the code constants.
- [ ] 9. mctl-gitops PR, bundled with the #672 observability work and under its separate authorization: a Promtail `regex` + `metrics` stage in `bootstrap/templates/observability/loki.yaml` for `academy_attempts_index_degraded_total` and `academy_attempts_index_unobserved_total`, and `infra-components/observability/vm-rules/mctl-academy-alerts.yaml` with `AcademyAttemptsIndexNotUsable` (`increase(...[10m]) >= 3`, for 5m) and `AcademyAttemptsIndexUnobserved` (`increase(...[15m]) >= 10`, for 10m), with no `absent()`. (depends on 6) — DoD: the vm-rules tests in mctl-gitops pass, and the rules are dormant while the flag is off.

## Tests

Each test listed as red-without-guard fails on #673's code as merged and
passes with the guard.

- [ ] T1. Unit `tests/attempts-index-guard.test.mjs`: `classifyIndexState` maps a valid row with a matching definition to `present`, no index row to `absent`, `indisvalid=false` to `invalid` (with `ready` and `live` carried), a valid row with another definition to `mismatch`, and a thrown error, a timeout error or a malformed row (missing column, non-boolean `indisvalid`) to `unobserved`. Asserts `unobserved` is never `present` or `absent`.
- [ ] T2. Unit (red-without-guard), `tests/academy-mcp-progress.test.mjs` addition: for each state `absent`, `invalid`, `mismatch` and `unobserved`, an authenticated call returns `progress_unavailable` and a spy `getUserLatestAttemptsIn` is called 0 times. An unauthorized call and an unknown course keep their existing errors (`unauthorized`, `not_found`).
- [ ] T3. Unit: with state `present`, every existing progress case gives byte-identical output. Existing tests are only extended to inject a `present` guard; no assertion is removed or loosened.
- [ ] T4. PostgreSQL integration `tests/attempts-index-guard-pg.test.mjs` on disposable PostgreSQL 16 and 17 containers with synthetic rows: after running all migrations the state is `present`; after `DROP INDEX` it is `absent`; after `CREATE INDEX attempts_user_question_latest_idx ON attempts (user_id, question_id)` it is `mismatch`; and after a `CREATE INDEX CONCURRENTLY` with the exact definition cancelled by a short session `statement_timeout` (leaving it INVALID) it is `invalid`, with `indisvalid=false` reported.
- [ ] T5. PostgreSQL integration, probe bounds: (a) while another session holds `LOCK TABLE attempts IN ACCESS EXCLUSIVE MODE`, `probeOnce()` returns within `timeoutMs` + 1 s and the state is a definite state or `unobserved`, never a hang. (b) With the database stopped, or the connection refused, the state is `unobserved` with `reason`, not `absent`. Record the measured probe latency on 16 and 17 in the PR description.
- [ ] T6. Log contract: the emitted lines match the exact regexes the Promtail stage will use, carry no user id, token or SQL text (assert against a synthetic error message containing a marker string), are emitted on every degraded probe, and are emitted once on recovery.
- [ ] T7. Timer: with fake timers, ticks do not overlap while a probe hangs, `stop()` clears the interval, and the timer is unref'ed.
- [ ] T8. Wiring (red-without-guard): `mountPersonalMcp` without `attemptsIndexState` (and without a `registerTools` override) throws. With it, a real `/mcp/me` call through the router under state `absent` returns the `progress_unavailable` tool error, while PRM and AS metadata still answer 200.
- [ ] T9. Boot with `ACADEMY_MCP=on`, `ACADEMY_MCP_AUTH=on` and the index dropped, on disposable PostgreSQL: the process starts, `/readyz` is 200, `/api/attempts` and the SPA work, `academy_get_progress` returns `progress_unavailable`, and an `attempts_index_state` `absent` line is logged.
- [ ] T10. Flag off (`ACADEMY_MCP_AUTH` unset, extending `tests/academy-flag-off.test.mjs` or a sibling): no guard is created, no catalog probe statement runs (asserted through an injected query spy or `pg_stat_activity`), and no `attempts_index_state` line appears.
- [ ] T11. Regression: the full `test:server` suite, including #673's `attempts-index-migration`, `attempts-progress-plan` and `concurrent-boot` tests and every OAuth fence, revocation and consent test, stays green and unmodified apart from the guard injection in T3.

## Rollback

- The change is code only: no migration and no data change. Roll back by
  reverting the PR and deploying the previous semver image through
  `mctl_deploy_service action=deploy`. No database step is needed.
- While `ACADEMY_MCP_AUTH` is off (production today), the guard is inert, so a
  rollback has no user-visible effect.
- If the guard wrongly refuses (for example a false `mismatch`) after the flag
  is on, set `ACADEMY_MCP_AUTH` off (this is the #672 runbook), confirm it is
  off on every pod, then roll back the image. Do not "fix" it by dropping or
  recreating the index under load.
- The gitops alert and Promtail stage are reverted by reverting that
  mctl-gitops PR. They are dormant without the flag, so their order relative to
  the image rollback does not matter.
