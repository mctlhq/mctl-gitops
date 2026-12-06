# Design: issue-674-w1b-follow-up-guard-against-a-missing-or

## Current state

Clone pinned at `6ef7983` (main, "Merge pull request #665"). PR #673 is still
OPEN, so several symbols below exist only in its diff (`gh pr diff 673`). They
are marked "(#673)".

- **Boot order**, `server/app.mjs` (around lines 90-160): `initDb()`, then
  `loadCourseCatalog()`, `assertAuthSecretConfigured()`,
  `assertZitadelConfigValid()` and `assertMcpAuthConfigValid()`. Any throw is
  fatal (`process.exit(1)`). Next comes `loadAcademyCatalog()` only when
  `ACADEMY_MCP=on`, then `mountPersonalMcp(app, { config: mcpAuthConfig,
  verifier, asServerMetadata, catalog, getUserAttemptLog })` and finally
  `mountAcademyMcp`. `mcpAuthConfig` (exported from `server/auth.mjs`) is
  undefined while `ACADEMY_MCP_AUTH` is off, so `mountPersonalMcp` mounts
  nothing then.
- **Migrations** run in `initDb()` (`server/db.mjs`) through node-pg-migrate
  with `singleTransaction: true` and `advisoryLockMode: "wait"`. On a rollout,
  only one pod applies migrations while the others wait inside `initDb()`,
  before they listen. A failed migration in production throws, so the pod does
  not start.
- **Migration `1755500000000_attempts-user-question-latest-index.mjs` (#673)**
  creates the index with a plain transactional `CREATE INDEX` under
  `SET LOCAL lock_timeout = '5s'`. It first looks the name up in
  `pg_index`/`pg_class` (`c.relname = 'attempts_user_question_latest_idx' AND
  i.indrelid = 'attempts'::regclass`) and compares `pg_get_indexdef()` against
  `format('CREATE INDEX attempts_user_question_latest_idx ON %I.%I USING btree
  (user_id, question_id, attempted_at DESC, id DESC) INCLUDE (correct,
  domain)', nspname, relname)`. It raises if the index is INVALID or has
  another definition, and `down()` drops it. Once the migration is recorded in
  `pgmigrations` it never runs again, so a later drop or restore is not
  repaired.
- **The progress read (#673)**: `getUserLatestAttemptsIn(userId, questionIds)`
  runs `LATEST_ATTEMPTS_IN_SQL`, a `CROSS JOIN LATERAL (... ORDER BY
  attempted_at DESC, id DESC LIMIT 1)` over the distinct scope ids. Its comment
  states that without the index it "degrades to one table scan per scope
  question". `docs/attempts-progress-read.md` (#673) documents the out-of-band
  `CREATE INDEX CONCURRENTLY` path and the `indisvalid` check.
- **The tool**, `server/academy/progress-tool.mjs`: `registerProgressTool(server,
  { catalog, getUserAttemptLog })`, which becomes `getUserLatestAttemptsIn` in
  #673. Handler order: identity from `extra.authInfo.extra.userId`, then
  `catalog.progressScope(courseId)`, read, `validLog`, stats. A failed read
  returns `typedError("progress_unavailable")` (`server/academy/mcp-result.mjs`)
  and logs the fixed line `[mcp] academy_get_progress: progress_unavailable`.
- **Transport**, `server/academy/mcp-me.mjs`: `createPersonalMcpRouter` runs
  method, cookie, Origin, IP rate limit, bearer, body and token checks, then
  per-token rate limiting, then builds an `McpServer` per request and calls
  `registerTools`. `mountPersonalMcp` throws if the catalogue or the reader is
  missing. Logging is `apiErrorLog` only (`server/middleware/request-log.mjs`:
  one JSON line `{"level","msg":"api_response","method","path","status","ms","code"}`,
  with no learner data).
- **Probes**, `server/app.mjs`: `/healthz` and `/livez` have no dependencies.
  `/readyz` runs `checkDbReady()` (`SELECT 1` on `pool`) and returns 503 on
  error. `pool` in `server/db.mjs` has `connectionTimeoutMillis: 5000` and no
  `statement_timeout` or `query_timeout`.
- **Anonymous `/mcp`** (`server/academy/mcp.mjs`) serves catalogue tools only
  and reads no attempts. **Web `GET /api/attempts`** uses `getUserAttempts`
  (`DISTINCT ON`), which #673 leaves unchanged. That route was a full scan
  before #673, so a missing index returns it to its pre-#673 cost; it does not
  make it worse than that.
- **Tests**: `node --test` files listed explicitly in `package.json`
  `test:server`. PostgreSQL-backed tests start a disposable Docker container
  (`tests/readyz-live.test.mjs`: `dockerAvailable()`, free ports). #673 adds
  `tests/attempts-index-migration.test.mjs` and
  `tests/attempts-progress-plan.test.mjs` on PostgreSQL 16 and 17.

Deployed state checked:
- `mctl_get_service_status(team=labs, service=mctl-academy)`: Argo app
  `labs-mctl-academy` is Healthy and Synced, image tag `0.1.108`, host
  `academy.mctl.ai`, base-service, `hasDatabase: true`.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`: image
  `0.1.108@sha256:c11e...`. `env` is only `APP_ENV` and
  `MCTL_ACADEMY_STATS_ADMINS`: there is **no `ACADEMY_MCP` or
  `ACADEMY_MCP_AUTH`**, so both are off in production. Resources are 200m/256Mi
  requests and 500m/512Mi limits. No `replicaCount` is set in the file, so the
  chart default applies; I did not read the replica count from the cluster.
- `$MCTL_GITOPS_ROOT/helm-charts/base-service/values.yaml`: chart defaults are
  liveness `/healthz` every 15 s and readiness `/readyz` every 10 s. The
  service values do not override them.
- `$MCTL_GITOPS_ROOT/bootstrap/templates/observability/loki.yaml` (lines
  ~211-243) and `infra-components/observability/vm-rules/seerrsense-alerts.yaml`:
  the established pattern for a `labs` service with no `/metrics` is a Promtail
  `regex` + `metrics` (Counter) stage on a fixed log substring, and a `VMRule`
  on `increase(...)`. No academy VMRule or Promtail stage exists today (grep for
  `academy` in `vm-rules/` found none).
- Not observed: the production `attempts` row count and whether the index
  exists in production. #673 is unmerged, so it cannot exist from the migration.
  The "438 rows" figure in #673 is second-hand. No database read was made.
- Not measured: PostgreSQL 16 and 17 reproduction. This sandbox has no
  `docker`, `psql` or `postgres` (`docker: command not found`). Every timing in
  this design is quoted from #673, not reproduced.

## Proposed solution

### Question 1: a fail-closed guard, where it lives, and what it reads

**Placement: a cached state checked in the tool handler, refreshed by a
background probe that runs only with `ACADEMY_MCP_AUTH` on.** Neither boot nor
`/readyz` refuses anything.

1. New module `server/academy/attempts-index-guard.mjs`:
   - `ATTEMPTS_INDEX_NAME = "attempts_user_question_latest_idx"`.
   - `ATTEMPTS_INDEX_PROBE_SQL`, a single read-only catalog statement:
     ```sql
     SELECT i.indisvalid, i.indisready, i.indislive,
            pg_get_indexdef(i.indexrelid) AS def,
            format('CREATE INDEX attempts_user_question_latest_idx ON %I.%I USING btree '
                   '(user_id, question_id, attempted_at DESC, id DESC) INCLUDE (correct, domain)',
                   n.nspname, t.relname) AS expected
       FROM pg_class t
       JOIN pg_namespace n ON n.oid = t.relnamespace
       LEFT JOIN pg_index i ON i.indrelid = t.oid
       LEFT JOIN pg_class c ON c.oid = i.indexrelid
      WHERE t.oid = 'attempts'::regclass
        AND (c.relname = 'attempts_user_question_latest_idx' OR i.indexrelid IS NULL)
     ```
     The implementer may restructure the query, but it must keep two
     properties. First, "attempts exists, no such index" returns a definite
     row or zero rows that can be told apart from an error. Second, the
     expected text is built exactly as the migration builds it. The
     recommended shape is two statements in one round trip: resolve
     `'attempts'::regclass` and the expected text, then left-join the index
     row.
   - `classifyIndexState(rowsOrError)`, a pure function returning
     `{ state: "present"|"absent"|"invalid"|"mismatch"|"unobserved", valid?, ready?, live?, reason? }`.
     A thrown error, a timeout, or a missing or ill-typed column gives
     `unobserved` with `reason: "query_failed"|"timeout"`. It never gives
     `present` or `absent`.
   - `createAttemptsIndexGuard({ query, intervalMs = 60_000, timeoutMs = 2_000, log, now })`
     returns `{ state(), probeOnce(), start(), stop() }`. The initial state is
     `unobserved`. `probeOnce()` runs the SQL with a client-side `pg`
     `query_timeout` of `timeoutMs` (a bound on the probe only, see Question 4)
     and updates the cached state. `start()` runs `probeOnce()` and then a
     `setInterval(...).unref()`. Probes never overlap: a tick is skipped while
     the previous one is still in flight.
2. `server/db.mjs` exports `queryAttemptsIndexState()`, a thin wrapper that runs
   the probe SQL on the module's `pool`, the same pool the progress read uses.
   It throws when `pool` is null (memory mode), so the state becomes
   `unobserved`. In memory mode the progress tool already reads memory, but
   production never runs memory mode (`initDb()` throws). In tests, memory mode
   injects a guard stub.
3. `server/app.mjs`: inside the existing `if (mountPersonalMcp(...))` wiring,
   build the guard only when `mcpAuthConfig` is set, `await guard.probeOnce()`
   once (it never throws; an error becomes `unobserved`), then call `start()`.
   Pass `attemptsIndexState: guard.state` into `mountPersonalMcp`. With the flag
   off nothing is created, so no query, timer or log line exists.
4. `server/academy/mcp-me.mjs` (`mountPersonalMcp`, deps only): accept
   `attemptsIndexState` and forward it to `registerProgressTool`. Like the
   catalogue and the reader, it is **required** when `registerTools` is not
   overridden, and `mountPersonalMcp` throws without it. A missing guard must
   not default to "present". The router (`createPersonalMcpRouter`), bearer,
   rate limits and every OAuth path are untouched.
5. `server/academy/progress-tool.mjs`: after the identity and scope checks and
   before the read, `if (attemptsIndexState().state !== "present")` log the
   fixed line `[mcp] academy_get_progress: progress_unavailable
   (attempts_index_not_present)` and return `typedError("progress_unavailable")`.
   No database round trip happens per call.

**What it reads:** `pg_index.indisvalid`, `indisready` and `indislive` (the
last two only distinguish "concurrent build in progress" from "failed build"
for the operator; both fail closed), and `pg_get_indexdef()` compared with the
migration's own expected text. That reuses the same comparison #673 already
tests on PostgreSQL 16 and 17, so a version-specific `pg_get_indexdef` format
would break the migration first.

**Cost per probe** (estimated, not measured here): one round trip, and the
statement touches only system catalogs (`pg_class`, `pg_namespace`,
`pg_index`) through OID and name lookups. It reads no row of `attempts`. At
the default 60 s interval that is one sub-millisecond catalog query per minute
per pod, against a readiness probe that already runs `SELECT 1` every 10 s.
`regclass` input and `pg_get_indexdef` are expected to take no lock on
`attempts`. T5 pins this: the probe must return within `timeoutMs` while
another session holds `ACCESS EXCLUSIVE` on `attempts`, either with a definite
state or as `unobserved`, and never hang.

**Rolling deploy.** Migrations run in `initDb()` under the advisory lock,
before a pod listens. While pod A builds the index in its uncommitted
transaction, every other new pod is blocked in `initDb()` and is neither
serving nor probing. Old pods (pre-#673 or pre-guard images) have no guard and
read through `getUserAttemptLog`, which does not depend on this index. So the
first probe of any serving new pod runs after the build has committed, and the
uncommitted index is never observed. `/readyz` is unchanged, so the rollout's
readiness gating behaves exactly as today.

**A migration that builds the index.** For the in-migration build, see above.
For the documented out-of-band `CREATE INDEX CONCURRENTLY` (#673 docs) while
pods serve: that path is used before deploying #673, when no new pod is
serving yet. If an operator later drops and rebuilds the index concurrently,
the guard reports `absent`, then `invalid` (`indisready=false` until the build
phase completes), then `present`. The tool fails closed for that window, which
is the intended behaviour.

**Could not observe versus observed absent.** These are separate states, each
with its own log level and alert. `unobserved` comes only from an error or a
timeout. `absent` comes only from a successful query with no matching index.
Both fail closed for the tool. Only `absent`, `invalid` and `mismatch` raise
the "index broken" alert. `unobserved` raises a separate, slower "cannot
observe" alert, because it more likely means a database outage, and
`/readyz` already covers that.

**Window of staleness.** If the index is dropped between two probes, calls can
take the slow path for up to one interval (60 s). Every call is still
rate-limited per IP and per token (`MCP_AUTH_INVARIANTS.meRateMax`,
`meTokenRateMax`). This residual is accepted and documented. See Question 4 for
why a timeout would only be an additional bound for it.

### Question 2: detection log line, metric and threshold

- Log contract, one JSON line in the `request-log.mjs` style:
  `{"level":"error","msg":"attempts_index_state","index":"attempts_user_question_latest_idx","state":"absent"}`.
  It adds `"valid","ready","live"` for `invalid` and uses `level:"warn"` with
  `"reason":"query_failed"|"timeout"` for `unobserved`. A non-`present` state is
  emitted on every probe, which gives a steady rate for a counter. `present` is
  emitted once on recovery and at the first successful boot probe. The line
  carries no identity, request data or error text.
- Metric: following the seerrsense precedent (Promtail `regex` + `metrics`
  stage in `bootstrap/templates/observability/loki.yaml`), two counters on the
  `labs` academy stream:
  `academy_attempts_index_degraded_total` (matches
  `"msg":"attempts_index_state","index":"attempts_user_question_latest_idx","state":"(absent|invalid|mismatch)"`)
  and `academy_attempts_index_unobserved_total` (matches `"state":"unobserved"`).
  The field order is fixed by the code (T6 pins it), so a regex is stable.
- Thresholds, in a VMRule `mctl-academy-alerts.yaml` (gitops PR under #672):
  - `AcademyAttemptsIndexNotUsable`: `sum(increase(academy_attempts_index_degraded_total{namespace="labs"}[10m])) >= 3`
    for 5m, severity warning. That is at least 3 degraded probes in 10 minutes
    lasting 5 minutes, so one transient blip during a planned rebuild does not
    page, but a dropped index alerts within about 10 minutes.
  - `AcademyAttemptsIndexUnobserved`: `sum(increase(academy_attempts_index_unobserved_total{namespace="labs"}[15m])) >= 10`
    for 10m, severity warning. It is slower on purpose because readiness
    already covers database outages.
  - Both alerts are dormant while `ACADEMY_MCP_AUTH` is off, because nothing
    emits the line. The rule must not use `absent()` on the counters, or it
    would fire whenever the flag is off.

### Question 3: scope

The guard is created only when `mcpAuthConfig` is set (`ACADEMY_MCP_AUTH=on`,
which by `assertMcpAuthConfigValid` also implies `ACADEMY_MCP=on`). It gates
only `academy_get_progress`, the one tool whose read requires the index. It is
kept out of:
- `/readyz`: failing readiness would remove the whole pod from the Service, web
  included, because of a degradation confined to one personal tool. That
  violates the "web paths unaffected" requirement and could take the site down
  through a single operator error.
- the anonymous `/mcp`, which reads no attempts.
- `GET /api/attempts` and the other web paths, which do not use
  `LATEST_ATTEMPTS_IN_SQL`.
- the OAuth paths (PRM, AS metadata, token, revoke, connections): the guard
  does not change mounting, so discovery and revocation keep working while the
  tool is refused.

### Question 4: what is not acceptable, and `statement_timeout`

- A `statement_timeout` (pool-wide, role-level or `SET LOCAL`) is **not** a
  substitute for the index. It would turn a 42-62 s correct answer into a
  guaranteed failure after N seconds, still burning a full table scan up to N
  seconds per call. It would hide the operator error instead of naming it, and
  a pool-wide value would also cut legitimate long statements (migrations
  through the same URL, admin stats). This proposal adds none.
- The only timeout introduced is the client-side `query_timeout` on the
  catalog probe itself. It bounds the guard, not the learner's read, so a hung
  catalog query becomes `unobserved` instead of freezing the guard.
- If a bound on the progress read is ever wanted, it would cover the residual
  "dropped between two probes" window (at most one interval) and a guard bug.
  It must be per statement (`SET LOCAL statement_timeout` in a transaction
  around `LATEST_ATTEMPTS_IN_SQL` only), sized well above the indexed latency,
  and it must keep the existing `progress_unavailable` mapping. That would be
  additional defence in depth next to the migration and the guard, not a
  replacement. It is left out of this proposal and recorded as an option.

## Alternatives

1. **Refuse at boot: exit the process, or do not mount `/mcp/me`, when the
   index is not `present`.** Exiting takes down the web app for a
   personal-tool problem. Not mounting is a one-shot decision: an index dropped
   after boot is never detected, recovery needs a restart, and a transient
   `unobserved` at boot would disable the surface until the next restart. It
   also changes the PRM/AS metadata surface, which is adjacent to the fenced
   OAuth code. Dropped.
2. **Fail `/readyz` (or add a readiness gate) when the index is not usable.**
   That makes the whole pod unready, web included. During an out-of-band
   concurrent rebuild every pod would go unready together and the site would be
   down. Dropped. A separate `/readyz/mcp-me` endpoint was also rejected:
   nothing consumes it, and as an unauthenticated URL it would publish schema
   state.
3. **Check the catalog on every tool call.** This is always fresh, but it adds
   a round trip per call, makes a catalog stall a per-call stall, and still
   needs the same `unobserved` handling. The cached, periodic probe costs about
   one query per minute per pod and its staleness is bounded. Dropped in favour
   of the cache.
4. **A pool-wide `statement_timeout`.** Rejected per Question 4.
5. **Re-check in the migration runner at every boot (an idempotent "ensure
   index" step).** Building the index at boot reintroduces the lock and
   `CONCURRENTLY` deadlock issues #673 documents, and silently repairs an
   operator error instead of surfacing it. Detection plus a runbook is safer.
   Dropped.

## Platform impact

- **Migrations:** none. The guard only reads catalogs.
- **Backward compatibility:** with `ACADEMY_MCP_AUTH` off (production today,
  per `values.yaml`) there is no behaviour change and no query. With it on and
  the index present, outputs are byte-identical. The only new observable is the
  `progress_unavailable` refusal when the index is not usable, which uses the
  existing error code.
- **Resources:** one catalog query per 60 s per pod with AUTH on, and one timer.
  Memory impact is negligible.
- **Dependency:** requires PR #673 merged. The expected definition must match
  #673's migration text exactly. T4 asserts `present` right after running the
  real migration, so any divergence turns CI red.
- **Risks and mitigations:**
  - A false `mismatch` because `pg_get_indexdef` text differs on another
    PostgreSQL version would fail closed and alert. The integration tests run
    on PostgreSQL 16 and 17 as #673's do, and the migration would already fail
    on such a version.
  - The probe could block behind a lock. It is bounded by `query_timeout`,
    gives `unobserved`, and T5 pins it.
  - Log noise while degraded: one line per pod per minute, which is bounded.
  - Staleness window of up to 60 s after a drop: documented and rate-limited.
    A per-statement timeout remains an optional additional bound.
- **Observability repo:** the Promtail stage and VMRule live in mctl-gitops
  and go with #672's PR (public repo, so no personal data, which the log line
  already guarantees).
