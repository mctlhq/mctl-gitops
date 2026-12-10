# Tasks: issue-670-w1b-task-5-operator-script-for-oauth-cli

Scope guard for the implementer: synthetic data and throwaway databases only. No real
client, no run against any deployed database, no migration, no change to
`ACADEMY_MCP`/`ACADEMY_MCP_AUTH`, no release or deploy. Do not touch the files of PR
#668 (`scripts/migrate.mjs`, `server/app.mjs`, `server/db.mjs`,
`server/academy/mcp-me.mjs`, `server/academy/progress-tool.mjs`, `migrations/`).

- [ ] 1. Add `server/academy/oauth-client-policy.mjs` (pure): `CLIENT_ID_RE`,
  `HTTPS_REDIRECT_ALLOWLIST` (`https://claude.ai/api/mcp/auth_callback` only),
  `classifyRedirectUri`, `validateCreateSpec`, `specDigest` and `dbErrorSummary`, with
  scopes, auth method and PKCE taken from `MCP_AUTH_INVARIANTS`. — DoD: no I/O and no
  better-auth import; T1 green.
- [ ] 2. Extract `revokeOnce` and its retry loop from
  `server/routes/account-connections.mjs:34-60,107-120` into
  `server/academy/oauth-revoke.mjs` (`revokePair`, `revokePairWithRetry`) and import
  them in the route. — DoD: the moved code is byte-identical in logic, and
  `tests/account-connections*.test.mjs`, `tests/oauth-revocation-*.test.mjs` and
  `tests/oauth-fence*.test.mjs` pass unchanged.
- [ ] 3. Add `server/academy/oauth-client-store.mjs` (depends on 1, 2): `preflight`,
  `resolveResource`, `createClient` (idempotent, reused-id refusal, no
  `oauthResource` writes), `disableClient` (mark, per-pair sweep via
  `revokePairWithRetry`, verify, up to 3 passes, never delete), and `listClients`
  (allow-list projection and aggregates only). — DoD: T2-T11 and T13 green.
- [ ] 4. Add `scripts/oauth-client.mjs` (depends on 3): `parseArgs` strict, the
  `create|disable|list` subcommands, `--dry-run`, `DATABASE_URL` from env only,
  `dbSslConfig()`, JSON receipts on stdout, redacted errors on stderr, and exit codes
  0/1/2/3/4. The disable receipt carries `rerun_after` (mark time + 600 s). — DoD: it
  imports neither `server/auth.mjs` nor `server/app.mjs`; T3, T8 and T10 drive it as
  a child process.
- [ ] 5. Add `tests/oauth-client-policy.test.mjs` and
  `tests/oauth-client-script.test.mjs`, and append both to `test:server` in
  `package.json` (depends on 4). — DoD: they run in CI against PostgreSQL, and under
  `CI` a missing database throws instead of skipping (`createThrowawayDb`).
- [ ] 6. Document the operator procedure in `docs/mcp-oauth-request-fence.md` (new
  section "OAuth clients"): run inside the application container, the preflight, the
  receipts, the `disable` re-run after `rerun_after`, never deleting a client, and the
  redirect policy and how an https entry is added by PR. — DoD: the doc names no real client and no production
  command output.
- [ ] 7. Open the PR with the T15 mutation table in its description, and request the
  independent review required by the issue before any approval. — DoD: all checks
  green, `claude-review.yml` has no unaddressed P1/P2, and no merge by the
  implementer.

## Tests

- [ ] T1. Policy matrix (pure). Accepted: `http://127.0.0.1:33418/callback`,
  `http://[::1]:33418/callback`, `http://localhost:33418/callback`,
  `https://claude.ai/api/mcp/auth_callback`. Refused, each with a named problem:
  no port, port 0, `https://127.0.0.1:1/x`, `http://example.com:8080/cb`,
  `https://claude.ai/api/mcp/auth_callback/`, `...?x=1`, `...#f`, `http://u:p@127.0.0.1:3000/cb`,
  `*`, non-normalised (`HTTP://127.0.0.1:3000/cb`, `http://127.0.0.1:3000/a/../cb`),
  mixed classes in one spec, duplicates, more than 8 URIs, an empty name, an actor
  containing `@`, an `http:` product uri. The scopes in the produced row deep-equal
  `MCP_AUTH_INVARIANTS.scopes`.
- [ ] T2. Full flow for a script-created client. The CLI `create` registers
  `syn-loopback` with `http://127.0.0.1:9/cb` (the `makeFlow` REDIRECT). Then
  `makeFlow().fullFlow` with `OFFLINE_SCOPE` yields an access and a refresh token, and
  `/mcp/me` answers 200 with that bearer. The stored row has
  `tokenEndpointAuthMethod 'none'`, `requirePKCE true`, `clientSecret` and `contacts`
  NULL, and exactly one `oauthClientResource` row equal to `RESOURCE`.
- [ ] T3. Exact-match and PKCE for the script-created client: a redirect differing by
  a trailing slash, a port or a host spelling gets no code; a missing PKCE challenge,
  or `plain`, gets no code; an authorize or token request without `resource`, or
  with `/mcp`, gets 400 `invalid_target`; a scope `openid`, `profile` or `email` is
  refused.
- [ ] T4. Idempotency: `create` twice with the same spec gives exit 0, `unchanged`, and
  the same row and `updatedAt`. The same id with another name or URI gives exit 2,
  `conflict`, and the row is unchanged. Two concurrent `create` calls produce one row,
  one `created` and one `unchanged`.
- [ ] T5. Refusals write nothing: an unknown or extra `oauthResource` row, a disabled
  id, an id with leftover `academy_oauth_pair_fence` rows and no client, and
  `--dry-run`. Each is followed by a snapshot diff of all OAuth tables showing no
  change.
- [ ] T6. Disable, then 401. Two synthetic learners connect `syn-loopback` (one with
  `offline_access`). After `disable`, both access tokens get 401 at `/mcp/me` with
  `WWW-Authenticate`, both refresh grants are refused at `/oauth2/token`, a new
  authorize gets no code, `GET /api/account/connections` no longer lists the client,
  and the counts of consent, grant, access, refresh and code rows for the client are
  0. A second client's tokens keep working.
- [ ] T7. The D1 window: a consent POST built from a query signed before `disable` and
  submitted after it. Record whether the provider writes a consent. In both cases no
  token from it is accepted at `/mcp/me`, and a re-run `disable` returns the counts
  to 0. The measured provider behaviour is written into the doc (task 6).
- [ ] T8. `disable` is idempotent: the second run exits 0 and keeps the first
  `disabledBy`/`disabledAt`. An unknown id exits 2. Injecting a `40P01` on one pair
  (via a test pool wrapper) gives a retry, then success; a persistent failure gives
  exit 3 with counts.
- [ ] T9. No audit or operator data leaks: the responses of `/oauth2/public-client`,
  `/oauth2/public-client-prelogin` and `/oauth2/get-client` (session) and the
  connections list for the script-created client do not contain `metadata`, `actor`,
  `specDigest` or `disableReason`. If the provider returns `metadata`, the test fails
  and the design falls back to Alternative B.
- [ ] T10. Secret hygiene of the CLI. Across every T2-T8 invocation, stdout and stderr
  contain none of: the `DATABASE_URL` password or string, any access/refresh token or
  its hash, a code, a user id, a session id, or a learner name or e-mail. A forced DB
  error prints only `sqlstate`/`constraint`. `--database-url`, `--secret` and
  `--contact` are rejected as unknown options.
- [ ] T11. Preflight: on a throwaway DB migrated only up to `1755300000000` (copying
  `migrations/` without the fence file, as `tests/oauth-migration-boot.test.mjs` T17
  does), every command exits 4 and writes nothing. Without `EXECUTE` on
  `pg_control_system()` for the role, it also exits 4.
- [ ] T12. No HTTP route: the T16 endpoint fixture and `blockedAuthPaths` are
  unchanged, and a static scan asserts no file under `server/` imports
  `oauth-client-store.mjs` and the script imports neither `server/auth.mjs` nor
  `server/app.mjs`. `POST /api/auth/oauth2/create-client`, `/oauth2/register` and
  `/admin/oauth2/create-client` still write nothing (re-run of T21's shape).
- [ ] T13. Flag off: with `ACADEMY_MCP_AUTH` unset in the process, `list` and
  `disable` work on a DB holding a script-created client, and `/mcp/me` is not
  mounted.
- [ ] T14. Revert cell R1: rows created by the script are honoured by the provider
  without the script present (T2's flow passes when the client row is created by the
  CLI and the flow runs from a process that never imported the store module).
- [ ] T15. Mutation (revert) matrix, run by the implementer and recorded in the PR.
  Reverting each of these individually turns a named test red: `requirePKCE` (T3),
  scopes from invariants (T1), the redirect class check (T1/T3), mark-before-sweep
  (T6), the verify pass (T8), the error redaction (T10), the reused-id refusal (T5),
  and the preflight (T11).

## Rollback

Nothing in this change runs on its own: there is no route, flag, migration or
scheduled job. Revert the PR (merge commit, never squash) to remove the script and
modules. The extraction in task 2 reverts with it, and the route behaves identically
either way. Client rows created later by a separately approved pilot are data, not
code. They outlive a revert, are ignored while `ACADEMY_MCP_AUTH` is off, and can be
disabled without the script by the documented manual SQL: `UPDATE "oauthClient" SET
disabled = true`, then the manual-removal transaction of
`docs/mcp-oauth-request-fence.md` per learner. No schema needs to be rolled back.
