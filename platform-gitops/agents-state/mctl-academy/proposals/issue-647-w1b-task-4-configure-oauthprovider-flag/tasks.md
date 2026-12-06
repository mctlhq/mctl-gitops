# Tasks: issue-647-w1b-task-4-configure-oauthprovider-flag

- [ ] 1. Move `migrations-staged/oauth/1755200000000_oauth-provider-schema.mjs` to `migrations/` with `git mv`. Keep the timestamp (newest existing is `1755100000000`), rewrite the header to "active", keep the table, index and FK SQL byte-identical, and state in the header that `name`/`uri`/`icon` are operator-set, non-personal client metadata. DoD: `git diff -M` shows a rename with header-only changes before task 2.
- [ ] 2. (depends on 1) In `up`, add the CHECK constraints `oauthClient_contacts_absent` (`"contacts" IS NULL`), `oauthClient_public_only` (`coalesce("tokenEndpointAuthMethod", '') = 'none'`) and `oauthClient_no_secret` (`"clientSecret" IS NULL`), then `REVOKE ALL` on the seven tables `FROM PUBLIC, academy_readonly`. `down` stays as is. DoD: `bun run migrate` and `bun run migrate:down` both succeed on the CI database shape (with `academy_readonly` present).
- [ ] 3. (depends on 1) Retire staging:
  - delete `migrations-staged/`, `scripts/migrate-oauth-staged.mjs`, the `migrate:oauth-staged*` scripts in `package.json` and the `migrations-staged/**/*.mjs` include in `tsconfig.check.json`;
  - in `.github/workflows/ci.yml`, replace the four staged steps with "Migrate up again after down" (`bun run migrate`) after the existing `bun run migrate:down`, plus a psql check that `pgmigrations_oauth_staged` does not exist.

  DoD: `grep -r "oauth-staged\|migrations-staged" --exclude=CHANGELOG.md` finds nothing.
- [ ] 4. (depends on 3) Rename `tests/helpers/staged-oauth-db.mjs` to `tests/helpers/oauth-db.mjs` (drop `migrateStaged`), `tests/oauth-staged-migration.test.mjs` to `tests/oauth-migration.test.mjs`, and `tests/oauth-staged-boot-guard.test.mjs` to `tests/oauth-migration-boot.test.mjs`. Update the `test:server` list. DoD: the listed files exist and the old names are gone from `package.json`.
- [ ] 5. In `server/academy/mcp-auth.mjs`:
  - extend `MCP_AUTH_INVARIANTS` with `accessTokenTtlSeconds: 900`, `refreshTokenTtlSeconds: 2592000`, `refreshRotation: "every-use"`, `storeTokens: "hashed"`, `tokenEndpointAuthMethods: ["none"]`, `loginPage: "/login"`, `consentPage: "/oauth/consent"` and `blockedAuthPaths` (the plugin's client-writing endpoints);
  - add the pure `mcpAuthProviderOptions(config)`;
  - change `mcpAuthPlugins(config, { oauthProvider })` to return `[]` when `config` is undefined and the single plugin otherwise.

  Map each option onto the real 1.7.29 option name by reading the installed package. DoD: the file still has no better-auth import, and the existing `tests/academy-mcp-auth.test.mjs` passes after its `mcpAuthPlugins` expectation is updated for the configured case only.
- [ ] 6. (depends on 5) In `server/auth.mjs`:
  - import `oauthProvider` from `@better-auth/oauth-provider` and pass it to `mcpAuthPlugins`;
  - update the single `[mcp-auth]` boot line;
  - in `handleAuthRequest`, when `mcpAuth.config` is set, answer every path in `MCP_AUTH_INVARIANTS.blockedAuthPaths` exactly as an unknown `/api/auth` path.

  DoD: with the flag off, the fingerprint equals `tests/fixtures/auth-options-fingerprint.json`.
  - narrow, do not delete, the existing "T3 no provider import" guard in `tests/academy-mcp-auth.test.mjs` (lines 108-125 on main). It currently forbids `@better-auth/(oauth-provider|cimd)` in every `server/` file, so this task's import turns it red. Replace it with an allow-list: `@better-auth/oauth-provider` may be imported only by `server/auth.mjs`, and `@better-auth/cimd` by no file under `server/`. DoD: the narrowed guard is green on this branch, and goes red if the import is added to any other `server/` file or if any `server/` file imports `@better-auth/cimd`. Record that in the revert matrix.
- [ ] 7. (depends on 6) Regenerate fixtures with `node scripts/gen-auth-fixtures.mjs`. Teach it to also write `tests/fixtures/auth-options-fingerprint-mcp-auth-on.json` (valid flag-on env) and `tests/fixtures/oauth-provider-endpoints.json` (the plugin's endpoint paths). DoD: the base fixture is byte-unchanged, and the new fixtures contain no secret-looking value.
- [ ] 8. (depends on 4, 6, 7) Write and update the tests listed below. DoD: `bun run format:check`, `bun run lint`, `bun run typecheck` and `bun run test:server` all pass locally and in CI.
- [ ] 9. Open the PR on a non-`_` branch:
  - conventional title, e.g. `feat(auth): flag-gated oauthProvider and activate OAuth tables`;
  - body with `Refs #637, #634` (no closing keyword);
  - an explicit "migration runs at the next pod boot after release" paragraph, with the production impact (seven empty tables, no change to existing tables) and the rollback path;
  - the verified revert matrix from design.md.

  DoD: claude-review has no unaddressed P1/P2, and no mctl-gitops file is touched.

## Tests

- [ ] T1. `oauth-migration.test.mjs`: up/down/up through the real boot path. `initDb()` (spawned like the current T8) creates the seven tables. `node scripts/migrate.mjs down` removes exactly them, and the non-OAuth column snapshot is unchanged. `initDb()` again re-creates them. Each step leaves `pgmigrations` with the expected rows, and no `pgmigrations_oauth_staged` exists.
- [ ] T2. Schema equals the installed 1.7.29 `oauthProvider(...).schema` (the existing `expectedFromModel` and `EXPECTED_FK`, kept). In addition, the three CHECK constraints exist on `oauthClient` by name.
- [ ] T3-T6. The existing adapter round trip, user-delete cascade, session-delete SET NULL and hashed-token tests, now run on a DB migrated by `migrateMain` only.
- [ ] T7. Static guard: `scripts/migrate-oauth-staged.mjs` and `migrations-staged/` are absent; no `package.json` script or `ci.yml` step mentions `oauth-staged`.
- [ ] T8. `initDb()` creates exactly the seven OAuth tables and the `1755200000000_oauth-provider-schema` row.
- [ ] T9. Static guard:
  - exactly one `migrations/` file creates `oauth*` tables;
  - no `migrations/` file matches `/insert\s+into\s+"?oauth/i`;
  - `server/db.mjs` and `scripts/migrate.mjs` do not reference `migrations-staged`;
  - the runtime `COPY` lines of the Dockerfile copy `migrations` and never the whole context.
- [ ] T10. Grants: for each of the seven tables, `has_table_privilege('academy_readonly', t, 'SELECT,INSERT,UPDATE,DELETE')` is false, and `information_schema.column_privileges` has no row for grantee `academy_readonly` on any `oauth%` table.
- [ ] T11. CHECK refusals: inserting an `oauthClient` with non-null `contacts`, a non-null `clientSecret`, `tokenEndpointAuthMethod` `client_secret_basic` or NULL each fails with `23514`.
- [ ] T12. Fingerprint (`auth-options-fingerprint.test.mjs`): flag unset, `On` and `true` equal the base fixture. Valid `on` equals the flag-on fixture, which differs from the base only by one `plugin:oauth-provider` entry appended to `plugins`.
- [ ] T13. Flag off (`academy-flag-off`/`academy-mcp-auth-boot` suites unchanged, plus probe): every `PROBE_PATHS` entry keeps its base status, `/mcp` and `/mcp/me` included.
- [ ] T14. Flag on (`academy-mcp-auth-on.test.mjs`):
  - the Hono route table equals `app-routes-mcp-on.json`;
  - the root well-knowns and `/mcp/me` keep their base statuses;
  - `/mcp` refuses `Authorization`/`Cookie`;
  - `/api/auth/oauth2/register` and every `blockedAuthPaths` entry behave like the control path;
  - exactly one `[mcp-auth]` line is logged.
- [ ] T15. Flag on, `academy-mcp-auth-provider.test.mjs`, throwaway DB through `initDb()`:
  - (a) AS metadata has `code_challenge_methods_supported` equal to `["S256"]`, no `registration_endpoint`, `authorization_response_iss_parameter_supported: true`, and `scopes_supported` equal to `["academy:progress.read", "offline_access"]`, so free of `openid`/`profile`/`email`;
  - (b) an authorize/token request with an unknown `resource` gets `invalid_target`, one with an unknown scope gets `invalid_scope`, and `openid`, `profile` or `email` yield no code;
  - (c) a missing `code_challenge`, `plain`, or a redirect differing by one character is rejected;
  - (d) a synthetic public client seeded server-side, with its `oauthClientResource` link, completes a code flow; the stored `oauthAccessToken.token` differs from the bearer value and equals the plugin hash, the access-token `expiresAt` is about 900 s ahead, and without `offline_access` no refresh token is returned;
  - (e) with `offline_access` a refresh token is returned, it is stored as the plugin hash, and its `expiresAt` is about 30 days ahead;
  - (f) `grant_type=refresh_token` returns a new refresh token, the old row gets `rotatedAt`, and reusing the old token gets `invalid_grant` (`refreshTokenReuseInterval` stays at its default 0);
  - (g) `DELETE /api/account` for that user removes its consent, access and refresh rows, and a second user's rows stay.
- [ ] T16. Endpoint inventory: the plugin's endpoint paths equal `tests/fixtures/oauth-provider-endpoints.json`, and every client-writing path in it is in `blockedAuthPaths`.
- [ ] T17. Rollback-order probe: on a throwaway DB with the migration applied, running the runner over a copy of `migrations/` without the new file succeeds and all seven tables remain. This documents revert-matrix cell 2.
- [ ] T19. Narrowed provider-import guard (`academy-mcp-auth.test.mjs`, formerly "T3 no provider import"): only `server/auth.mjs` imports `@better-auth/oauth-provider`, and no `server/` file imports `@better-auth/cimd`. Revert matrix: adding the import to `server/app.mjs` turns it red, and so does adding a CIMD import anywhere in `server/`.
- [ ] T18. `academy-mcp-auth-wiring.test.mjs` still passes, because the new `academy-mcp-auth-provider.test.mjs` is listed in `test:server`.

## Rollback

1. Turn nothing on. The flag stays off, so the provider is never registered in production and the tables stay empty and inert. This is also the first-line mitigation for any doubt about the code.
2. To remove the code but keep the schema (preferred, low risk): revert the code changes on `main` and keep `migrations/1755200000000_oauth-provider-schema.mjs`, then cut a new release. The boot order check passes, because the file still exists.
3. To roll the image back: deploy `0.1.103`. It boots on a database that has the migration applied ("No migrations to run!", verified with its real `initDb()`) and leaves the seven tables empty. Nothing has to run first.
   - Removing the schema too is optional: while an image that contains the file is running, run `node scripts/migrate.mjs down` deliberately, once (never at boot). It drops the seven tables without CASCADE.
4. No GitOps state, Vault secret or client registration needs undoing, because this slice changes none.
