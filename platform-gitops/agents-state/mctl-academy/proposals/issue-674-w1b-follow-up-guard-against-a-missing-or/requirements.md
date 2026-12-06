# Fail-closed guard and detection for a missing or INVALID attempts index on the personal MCP progress tool

## Context

PR #673 (G1b-B1/B2 of epic #634, refs #667) adds the covering index
`attempts_user_question_latest_idx ON attempts (user_id, question_id,
attempted_at DESC, id DESC) INCLUDE (correct, domain)` (migration
`1755500000000_attempts-user-question-latest-index`). It also changes
`academy_get_progress` (`server/academy/progress-tool.mjs`) to read through
`getUserLatestAttemptsIn` (`LATEST_ATTEMPTS_IN_SQL` in `server/db.mjs`), which
makes one index descent per course-scope question. Without that index the
statement still returns the right answer but does one table scan per scope
question. #673 reports about 42-62 s per call on 4 million synthetic rows,
against 3.5 s for the old full-log read, and the pool has no
`statement_timeout`. The index can only disappear or go INVALID through an
operator error: dropping it, running `down`, restoring a database without it,
or leaving behind a failed `CREATE INDEX CONCURRENTLY`. Nothing detects any of
these today. The review of #673 recorded this as a known residual.

This issue asks for research only: a proposal for a fail-closed guard on the
personal MCP surface, a detection signal with an alert threshold, a scoping
rule (personal surface only, never web paths or the anonymous `/mcp`), and a
position on `statement_timeout`. It does not authorize code, a migration, a
release, a deployment, flag changes or real accounts. `ACADEMY_MCP` and
`ACADEMY_MCP_AUTH` stay off everywhere.

## User stories

- AS the operator of `labs/mctl-academy` I WANT `academy_get_progress` to refuse fast when the attempts index is absent, INVALID or has another definition SO THAT a broken schema cannot turn every personal progress call into a 40-60 s table scan.
- AS the operator I WANT one structured, learner-free log line and an alert when the index is not usable, or when its state cannot be read, SO THAT an operator error is noticed within minutes, not through a latency complaint.
- AS a learner using the web app I WANT the website, `/readyz` and `/api/*` to keep working whatever the index state SO THAT a problem confined to the personal MCP tool never takes the site down.
- AS a reviewer I WANT "could not observe the catalog" kept distinct from "observed absent" SO THAT a failed catalog read is never reported as a healthy index or as a missing one.

## Acceptance criteria (EARS)

Guard scope
- WHILE `ACADEMY_MCP_AUTH` is not `on` (that is, `mcpAuthConfig` is undefined in `server/auth.mjs`), THE SYSTEM SHALL issue no attempts-index catalog query, start no probe timer and emit no index-state log line.
- WHILE `ACADEMY_MCP_AUTH` is `on`, THE SYSTEM SHALL evaluate the attempts-index state at boot, after `initDb()` has applied migrations, and then periodically at a fixed interval (default 60 s).
- THE SYSTEM SHALL NOT make `/healthz`, `/livez` or `/readyz` (status code or body), any `/api/*` route, the SPA, or the anonymous `/mcp` adapter depend on the attempts-index state.
- THE SYSTEM SHALL NOT exit or fail boot because of the attempts-index state.

State model
- THE SYSTEM SHALL classify the index into exactly one of `present`, `absent`, `invalid`, `mismatch` or `unobserved`.
- WHEN the catalog query succeeds and finds an index named `attempts_user_question_latest_idx` on `attempts` with `pg_index.indisvalid = true` whose `pg_get_indexdef()` equals the expected definition (the one migration `1755500000000` compares against), THE SYSTEM SHALL classify the state as `present`.
- WHEN the catalog query succeeds and finds no index of that name on `attempts`, THE SYSTEM SHALL classify the state as `absent`.
- WHEN the catalog query succeeds and finds the index with `indisvalid = false`, THE SYSTEM SHALL classify the state as `invalid`, recording `indisready` and `indislive` for the operator.
- WHEN the catalog query succeeds and finds a valid index of that name whose definition differs from the expected one, THE SYSTEM SHALL classify the state as `mismatch`.
- IF the catalog query throws, times out (bounded client-side, default 2 s), or returns a row shape it cannot interpret, THEN THE SYSTEM SHALL classify the state as `unobserved` and SHALL NOT classify it as `present` or `absent`.
- WHILE no probe has completed since boot, THE SYSTEM SHALL treat the state as `unobserved`.

Fail-closed tool behaviour
- WHILE the most recent state is anything other than `present`, WHEN `academy_get_progress` is called by an authenticated learner with a valid course scope, THE SYSTEM SHALL return the existing typed error `progress_unavailable` and SHALL NOT issue the attempts read (`getUserLatestAttemptsIn`).
- WHILE the most recent state is `present`, THE SYSTEM SHALL serve `academy_get_progress` exactly as #673 defines it, with byte-identical results.
- THE SYSTEM SHALL check the state in the tool handler from an in-memory value, with no database round trip per call.
- THE SYSTEM SHALL keep the existing handler order (identity, course scope, then guard, read, shape check, stats), so an unauthorized or unknown-course call keeps its current error.

Detection
- WHEN a probe yields any state other than `present`, THE SYSTEM SHALL write one JSON log line `{"level":"error","msg":"attempts_index_state","index":"attempts_user_question_latest_idx","state":<state>,...}` on every probe while the condition lasts, with `level` `warn` for `unobserved`.
- WHEN the state changes back to `present`, THE SYSTEM SHALL write one `{"level":"info","msg":"attempts_index_state","state":"present"}` line, and SHALL NOT log on every healthy probe.
- THE SYSTEM SHALL keep every index-state log line free of learner data, user ids, tokens, request data and SQL error text. Only the fixed fields above, plus the booleans `valid`, `ready` and `live` and a fixed `reason` code for `unobserved` (`query_failed` or `timeout`), are allowed.
- IF the guard refuses a tool call, THEN THE SYSTEM SHALL write the fixed line `[mcp] academy_get_progress: progress_unavailable (attempts_index_not_present)` with no identity, argument or state detail beyond that constant.

Statement timeout
- THE SYSTEM SHALL NOT introduce a `statement_timeout` (pool-wide or per statement) as part of this change. A query timeout on the progress read, if ever added, SHALL be an additional bound and never a replacement for the migration or the guard (see design, "Question 4").

## Out of scope

- Any change to the OAuth fence, consent, revocation or ledger code (#656, #661, #663), to `server/academy/bearer.mjs`, `oauth-fence.mjs`, `mcp-auth.mjs` or the provider schema migrations.
- Changing or re-running migration `1755500000000`, or adding a new migration. Creating, rebuilding or dropping any index in any environment.
- Enabling `ACADEMY_MCP` or `ACADEMY_MCP_AUTH`, connecting a real account or client, releasing or deploying.
- Guarding `GET /api/attempts` (`getUserAttempts`) or other web paths. They predate the index and degrade gracefully to the pre-#673 cost.
- A `/metrics` endpoint in the application. Detection uses the existing log-to-counter pattern.
- The mctl-gitops Promtail stage and VMRule themselves. This proposal defines their contract and threshold; the gitops PR goes with the #672 observability work.
- Any weakening of existing tests.

## Open questions

- The work depends on PR #673 merging. On the cloned `main` (6ef7983), `getUserLatestAttemptsIn`, `LATEST_ATTEMPTS_IN_SQL` and migration `1755500000000` do not exist yet. If #673 changes the index name or definition before merge, the expected-definition constant here must follow it.
- Probe interval: 60 s is proposed. A shorter interval narrows the window in which a just-dropped index is still believed `present` (up to one interval of slow calls) but adds catalog queries. The owner may prefer 30 s.
- Whether the guard's refusal should reuse `progress_unavailable` (proposed: it leaks no schema state to an external OAuth client) or use a distinct code.
- Whether the alert should page (Telegram) or only ticket while `ACADEMY_MCP_AUTH` is off everywhere. With the flag off no line is emitted, so the alert is dormant until activation.
- The performance numbers (42-62 s, 3.5 s) are #673's reports. This run had no Docker and no PostgreSQL, so nothing was reproduced on PostgreSQL 16 or 17 here. The cost of the catalog probe, the behaviour of `pg_get_indexdef` under a concurrent `ACCESS EXCLUSIVE` lock, and the exact `pg_get_indexdef` text on 16 versus 17 are unmeasured and are pinned by the integration tests in tasks.md.
