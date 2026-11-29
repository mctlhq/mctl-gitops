# Tasks: issue-639-w1b-task-2-academy-mcp-auth-flag-boot-as

Exactly one executable task. It adds no dependency, migration, route, client,
token issuance or GitOps change, and it enables no flag anywhere. If the work
appears to need any of those, or a change to `/mcp`, `server/zitadel.mjs` or a
sign-in path, stop and report rather than widening scope. The PR body uses
`Refs #639`, `Refs #637`, `Refs #634` and never a closing keyword. Branch name
must not start with `_`. Merge with a merge commit, never squash.

- [ ] 2. `ACADEMY_MCP_AUTH` flag, boot assertions and the inert OAuth seam (depends on task 1, merged in #638). Three steps:
  - Add `server/academy/mcp-auth.mjs` with `MCP_AUTH_FLAG`, `MCP_ME_PATH`, the deep-frozen `MCP_AUTH_INVARIANTS`, `isMcpAuthEnabled`, `readMcpAuthConfig(env, { isProduction })` and `mcpAuthPlugins(config)`, which returns `[]`. All of it is specified in design.md.
  - In `server/auth.mjs`: read the config at load, export `assertMcpAuthConfigValid()`, and append `...mcpAuthPlugins(mcpAuth.config)` to `plugins`.
  - In `server/app.mjs`: call `assertMcpAuthConfigValid()` right after `assertZitadelConfigValid()`.

  — DoD:
  - With the flag off (unset, and the values `On`, `true`, `1`, `" on"`, `"on "`), the `betterAuth` options fingerprint equals `tests/fixtures/auth-options-fingerprint.json`. That fixture is generated on base commit `929b216` *before* any source change, and the PR records the generating command. `app.routes` and the probed statuses equal the base, with `ACADEMY_MCP` both unset and `on`.
  - Every misconfiguration listed in requirements.md fails the boot with `[boot] Fatal:` and the named message.
  - With `ACADEMY_MCP_AUTH=on` and a valid configuration: the fingerprint and `app.routes` equal the flag-off ones, every probed OAuth and well-known path returns the base status, `/mcp` still refuses credentials, and exactly one `[mcp-auth]` warning line is logged.
  - No file under `server/` imports `@better-auth/oauth-provider` or `@better-auth/cimd`.
  - T1-T8 are in the explicit `test:server` list. The PR body shows, for each test, the guarded line that was reverted locally and the resulting failure (the revert matrix below).
  - `lint`, `typecheck`, `test:server`, `test:content`, the client build and the e2e suites pass. `claude-review.yml` shows no unaddressed P1/P2.
  - No change to `package.json` dependencies, `bun.lock`, `migrations/`, `client/`, `PRIVACY.md` or GitOps.

## Deferred - NOT TASKS FOR THIS IMPLEMENTER

Roadmap only. Each needs its own proposal and owner approval. Each must take its
values from `MCP_AUTH_INVARIANTS` and `readMcpAuthConfig().config`, never from
new literals.

| Former task | Content | Gate it inherits from task 2 |
|---|---|---|
| 3 | OAuth tables migration, explicit `ON DELETE CASCADE` on `userId`, `SET NULL` on `sessionId`, down migration | none (schema) |
| 4 | `oauthProvider` inside `mcpAuthPlugins` | `disableJwtPlugin`, DCR off, no CIMD, S256 only, one resource, one scope; replace the "not imported" test with "imported only by mcp-auth.mjs" |
| 5 | Operator client script | no DCR |
| 6 | Consent page | none |
| 7 | Bearer verifier `server/academy/bearer.mjs` | `subjectSource: "user.id"`, `emailMatching: false`, opaque next-use revocation |
| 8 | `/mcp/me` transport, PRM, AS metadata | mounted only under `mcpAuth.config`; PRM `resource === config.resource`; one AS on `issuerOrigin`; `cookieAuthOnResource: false` |
| 9 | `getUserAttemptLog` and the tie-break | none |
| 10 | `academy_get_progress` | none |
| 11 | Connected apps revocation | next-use revocation |
| 12 | Docs and PRIVACY.md draft | none |
| 13 | Test list wiring for 3-12 | none |

Token issuance in any deployed environment remains the separate G1b-issue owner decision.

## Tests

All in `test:server`. Synthetic values only, for example
`PUBLIC_BASE_URL=http://localhost:8080` outside production.

- [ ] T1. `tests/academy-mcp-auth.test.mjs`, reader unit tests: off for every non-`on` value; each `problem` case in requirements.md (missing `ACADEMY_MCP`, missing or empty URL, unparseable, `ftp:`, credentials, query, fragment, `http:` with `isProduction: true`, `PUBLIC_BASE_URL` with a path, cross-origin `BETTER_AUTH_URL`, default-port or upper-case host so that the round-trip fails); and the valid case, where `config.resource === "https://academy.example/mcp/me"` and `config` is frozen.
- [ ] T2. Same file: `MCP_AUTH_INVARIANTS` `deepStrictEqual` to the literal in design.md, frozen at every level; `mcpAuthPlugins(undefined)` and `mcpAuthPlugins(validConfig)` both `deepStrictEqual([])`.
- [ ] T3. Same file, static: no `server/**/*.mjs` contains an import of `@better-auth/oauth-provider` or `@better-auth/cimd`.
- [ ] T4. `tests/academy-mcp-auth-boot.test.mjs`, subprocess (`spawnSync` on `server/index.mjs` with `{ ...process.env, ... }`, as in `tests/db-hard-fail.test.mjs`, so it inherits the suite's `DATABASE_URL`; `initDb()` refuses to start without one, so the subprocess reaches the new assertion only after the DB step; outside production): `ACADEMY_MCP_AUTH=on` without `ACADEMY_MCP`, without `PUBLIC_BASE_URL`, without `BETTER_AUTH_URL`, and with a cross-origin or pathful base. Each exits non-zero with `[boot] Fatal:` and the expected message. The production-https case is covered at reader level in T1, because a production subprocess also needs a production database and `BETTER_AUTH_SECRET` before it reaches the check.
- [ ] T5. Extend `tests/academy-flag-off.test.mjs`: with `ACADEMY_MCP_AUTH` unset, every path listed in requirements.md returns the status recorded on base `929b216` (GET and POST), and `app.routes` equals `tests/fixtures/app-routes.json`.
- [ ] T6. `tests/academy-mcp-auth-on.test.mjs` (sets `ACADEMY_MCP=on`, `ACADEMY_MCP_AUTH=on` and valid URLs before importing `server/app.mjs`): the same path statuses as the T5 baseline with `ACADEMY_MCP=on`; `app.routes` equals the `ACADEMY_MCP=on` route fixture; `/mcp` with `Authorization: Bearer x` and with `Cookie` gets 400 `credentials_not_accepted`; `tools/list` returns exactly `academy_catalog`, `academy_course`; one `[mcp-auth]` line is logged.
- [ ] T7. `tests/auth-options-fingerprint.test.mjs`: a helper (`tests/helpers/auth-options-fingerprint.mjs`) serialises `auth.options` deterministically: sorted keys, functions as `fn:<name>`, plugin `id`s, and values under keys matching `/secret/i` redacted. It is run in a subprocess for flag unset, `On`, `true` and valid `on`. All four must equal `tests/fixtures/auth-options-fingerprint.json`.
- [ ] T8. `package.json`: all new files are in the explicit `test:server` list. A test asserts that the `test:server` script string names every `tests/academy-mcp-auth*.test.mjs` and `tests/auth-options-fingerprint.test.mjs`.

Revert matrix (each must turn red; record it in the PR body):

- strict `=== "on"` changed to a truthy or trimmed check: T1, T7;
- the `ACADEMY_MCP` check removed: T1, T4;
- the https-in-production check removed: T1;
- the bare-origin or same-origin check removed: T1, T4;
- the round-trip check removed: T1;
- `assertMcpAuthConfigValid()` call removed from app.mjs: T4;
- `mcpAuthPlugins` returning anything non-empty, or a route mounted under the flag: T2, T6, T7;
- an invariant value relaxed: T2;
- a plugin import added: T3;
- a test file dropped from `test:server`: T8.

## Rollback

The flag is unset in every environment, so task 2 is inert in production. If
it misbehaves, revert the mctl-academy PR, which is code and tests only, and
release. There is no data, schema, dependency or GitOps change to undo. If a pod
fails to boot because someone set `ACADEMY_MCP_AUTH=on` with a bad
configuration, remove the variable, which turns every task 2 check off.
