# Tasks: issue-642-w1b-task-3-oauth-provider-tables-migrati

- [ ] 1. Re-read the 1.7.29 model from the installed package
  (`node_modules/@better-auth/oauth-provider/dist/authorize-*.mjs` `const
  schema`, and `better-auth/dist/db/get-migration.mjs` type/FK/index rules) and
  confirm the seven tables and columns listed in design.md. DoD: every
  difference from design.md is resolved in favour of the installed package and
  noted in the PR body.
- [ ] 2. Add `migrations-staged/oauth/1755200000000_oauth-provider-schema.mjs`
  (depends on 1): raw-SQL `up()` creating `oauthClient`, `oauthResource`,
  `oauthClientResource`, `oauthRefreshToken`, `oauthAccessToken`,
  `oauthConsent` and `oauthClientAssertion`, with generator-named indexes,
  `ON DELETE CASCADE` on every `userId`, `clientId`, `refreshId` and
  `oauthClientResource` FK, and `ON DELETE SET NULL` on every `sessionId`.
  `down()` drops only those seven tables, without `CASCADE`. Add a header
  comment on staging and activation. DoD: the file imports nothing and
  passes lint, format and typecheck.
- [ ] 3. Add `tests/helpers/staged-oauth-db.mjs` (depends on 2):
  `createThrowawayDb`, `migrateMain`, `migrateStaged` (table
  `pgmigrations_oauth_staged`), a skip-with-reason when no database is
  available, and a hard failure when `CI` is set. DoD: throwaway DBs are
  dropped in `after()` with `WITH (FORCE)`.
- [ ] 4. Add `scripts/migrate-oauth-staged.mjs up|down` (depends on 2): refuses
  when `NODE_ENV` or `APP_ENV` is `production` and when `DATABASE_URL` is
  unset, otherwise runs the staged directory only. Optionally add a
  `migrate:oauth-staged` package script. DoD: a production env exits 1 without
  connecting (covered by T7).
- [ ] 5. Add `"migrations-staged/**/*.mjs"` to `tsconfig.check.json`
  `include`. DoD: `bun run typecheck` checks the staged file.
- [ ] 6. Add `tests/oauth-staged-migration.test.mjs` and
  `tests/oauth-staged-boot-guard.test.mjs` (depends on 3) and append both to
  the `test:server` list in `package.json`. DoD: both run and pass in the CI
  `client` job.
- [ ] 7. Extend the CI `migrations` job in `.github/workflows/ci.yml` (depends
  on 4): staged up, down, up and down between "Migrate up is idempotent" and
  "Migrate down reverses cleanly". DoD: the job is green and its log is the
  up/down/up record.
- [ ] 8. Open the PR on a non-`_` branch (for example
  `feat/oauth-staged-schema`) with `Refs #642`, `Refs #637`, `Refs #634` and
  no closing keyword (depends on 1-7). The PR body records the up/down/up
  output, the schema-versus-model comparison (including the deliberate FK
  action table), the cascade proof, the boot-creates-no-OAuth-table proof,
  and the revert matrix. It also confirms that `server/`, `migrations/`, the
  Dockerfile and GitOps are unchanged. DoD: `format:check`, `lint`,
  `typecheck`, `test:content`, `test:server` and all CI jobs are green, and
  `claude-review.yml` shows no unaddressed P1/P2.

## Tests

- [ ] T1. up/down/up on a throwaway DB after the `migrations/` chain: seven
  OAuth tables, then zero, then seven. The `pgmigrations` row count is
  unchanged, and after down every non-OAuth table's columns are unchanged.
- [ ] T2. Schema versus model: introspected tables, columns, types,
  nullability, uniques, composite unique and indexes equal
  `oauthProvider(...).schema` mapped by the 1.7.29 generator rules. FK
  `confdeltype` equals the explicit expected-actions table.
- [ ] T3. Adapter round trip through a test-only `betterAuth` instance with
  `oauthProvider`: one row per table, including `jsonb` arrays, written and
  read back unchanged.
- [ ] T4. Cascade: `DELETE FROM "user"` for user A, who has a client, a
  consent, a refresh token and an access token, succeeds and removes exactly
  A's rows. User B's rows are unchanged.
- [ ] T5. Session deletion keeps both token rows with `sessionId IS NULL`.
- [ ] T6. Hashed storage: `getOAuthProviderApi(...).hashToken` with
  `storeTokens: "hashed"` and with it omitted gives the same 43-character
  base64url value, not equal to the raw token. The row is found by the hash
  and not by the raw value.
- [ ] T7. `scripts/migrate-oauth-staged.mjs` with `NODE_ENV=production` and,
  separately, `APP_ENV=production` exits non-zero and prints a refusal.
- [ ] T8. `initDb()` against an empty throwaway DB creates no table named
  after any of the seven models and no `pgmigrations_oauth_staged`.
- [ ] T9. Static guard: no `migrations/` file mentions an OAuth model name,
  `server/db.mjs` and `scripts/migrate.mjs` do not mention
  `migrations-staged`, and no Dockerfile `COPY` ships it.
- [ ] T10. The existing T3 "no provider import" guard and
  `tests/account.test.mjs` stay green.
- [ ] T11. Revert matrix, run by hand and recorded in the PR body: removing a
  `userId` cascade turns T2 and T4 red; copying the staged file into
  `migrations/` turns T8 and T9 red; a `sessionId` cascade turns T5 red;
  dropping a column or index turns T2 red.

## Rollback

The slice is runtime-inert. Nothing under `server/`, `migrations/`, the
Dockerfile or GitOps changes, so production cannot hold these tables because
of this PR. Rollback is a plain `git revert` of the merge commit, which needs
no database action and no redeploy beyond the normal release. If someone ran
`scripts/migrate-oauth-staged.mjs up` against a non-production database, run
`scripts/migrate-oauth-staged.mjs down` there first. It drops only the seven
OAuth tables and the `pgmigrations_oauth_staged` bookkeeping rows.
