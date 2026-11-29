# Design: issue-642-w1b-task-3-oauth-provider-tables-migrati

## Current state

- `server/db.mjs`: `migrationsDir` resolves to `../migrations`. `initDb()`
  calls node-pg-migrate's `runner({ dir: migrationsDir, migrationsTable:
  "pgmigrations", direction: "up", singleTransaction: true, advisoryLockMode:
  "wait" })` on every boot. `server/app.mjs:88` awaits it, and in production a
  failure is fatal.
- `scripts/migrate.mjs` (`bun run migrate` / `migrate:down`) uses the same
  `migrations/` directory and `pgmigrations` table.
- `Dockerfile` runtime stage copies `server`, `shared`, `content`,
  `migrations` and build outputs. It copies no `scripts/` and nothing else at
  the repo root, so a new top-level directory never reaches the image unless a
  `COPY` names it.
- `migrations/` holds six files, the newest being
  `1755100000000_academy_readonly_role.mjs`. Tables `"user"` and `"session"`
  come from `1754607600000_better-auth-schema.mjs`, are written as raw SQL with
  `text` ids, and give `session.userId` an `on delete cascade`.
  `academy_readonly` gets column-level grants only and has no default
  privileges, so new tables are invisible to it.
- `server/auth.mjs` configures better-auth with `database: authPool` and the
  `genericOAuth` plugin only. There is no `oauthProvider` and no custom
  `generateId`, so ids are text. `package.json` already pins
  `@better-auth/oauth-provider` `1.7.29` next to `better-auth` `1.7.29`.
- `server/academy/mcp-auth.mjs` (task 2) freezes `MCP_AUTH_INVARIANTS`:
  `accessTokenFormat: "opaque"`, `disableJwtPlugin: true`.
  `mcpAuthPlugins()` always returns `[]`. `tests/academy-mcp-auth.test.mjs`
  ("T3 no provider import") fails if any file under `server/` imports
  `@better-auth/oauth-provider`.
- `server/routes/account.mjs` (`DELETE /api/account`) deletes the user and
  relies on FK cascades. `tests/account.test.mjs` covers attempts.
- CI (`.github/workflows/ci.yml`): the `client` job runs `npm run test:server`
  against a `postgres:17-alpine` service as superuser `postgres`, after
  `CREATE ROLE academy_readonly` and `bun run migrate`. The `migrations` job
  runs migrate up, up again, then down. Tests are plain `node --test`, and each
  file runs in its own process.
- Package facts, read from the npm tarballs of the pinned versions
  (`@better-auth/oauth-provider@1.7.29`, `better-auth@1.7.29`,
  `@better-auth/core@1.7.29`; the clone has no `node_modules`):
  - `oauth-provider/dist/authorize-*.mjs` `const schema` defines seven models:
    `oauthClient`, `oauthResource`, `oauthClientResource` (composite unique
    `[clientId, resourceId]`), `oauthRefreshToken` (no `modelName` key),
    `oauthAccessToken`, `oauthConsent` and `oauthClientAssertion` (only
    `expiresAt`). The plugin object exposes it as
    `schema: mergeSchema(structuredClone(schema), opts?.schema)`.
  - `sessionId` refs declare `onDelete: "set null"`, and the two
    `oauthClientResource` refs declare `"cascade"`. Every `userId`, `clientId`
    and `refreshId` ref declares none.
  - Default options: `storeTokens: "hashed"`. `storeToken("hashed", t)` is
    `defaultHasher(t)`, which is SHA-256 encoded as base64url without padding,
    43 characters. `storeToken` itself is internal, but it is reachable through
    the public export `getOAuthProviderApi(ctx, opts).hashToken(token, type)`,
    which calls `storeToken(opts.storeTokens, token, type)`.
  - `better-auth/dist/db/get-migration.mjs` maps Postgres types as follows:
    `string` to `text`, `boolean` to `boolean`, `number` to `integer`, `date`
    to `timestamptz`, `json`/`string[]` to `jsonb`, and ids/FK ids to `text`.
    Columns are `NOT NULL` unless `required: false`. FKs use
    `onDelete(field.references.onDelete || "cascade")`. Unique fields are
    inline `UNIQUE`. Non-unique indexes are named `<table>_<field>_idx`, and
    composite unique indexes `<table>_<f1>_<f2>_uidx` (`@better-auth/core`
    `getDatabaseIndexName`). Static `defaultValue`s are not emitted on create.

Deployed state checked:

- `mctl_get_service_status(labs, mctl-academy)`: ArgoCD `labs-mctl-academy`
  Synced/Healthy, image `0.1.102`, host `academy.mctl.ai`, `hasDatabase: true`.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`: `image.tag
  "0.1.102"`, and `env:` is `APP_ENV: production` and
  `MCTL_ACADEMY_STATS_ADMINS` only. `ACADEMY_MCP` and `ACADEMY_MCP_AUTH` are
  not set.
- The production database's live table list was not observed (no read-only
  tool exposes it). Whether any `oauth*` table already exists there is
  unknown. Nothing in this slice touches it.

## Proposed solution

### 1. Staged migration file

`migrations-staged/oauth/1755200000000_oauth-provider-schema.mjs`, in the same
style as `1754607600000_better-auth-schema.mjs`: raw `pgm.sql` DDL, a header
comment stating why it is staged and that only the activation slice may move
it. It contains no imports, and in particular not the plugin package.

`up()` creates, in FK order (every table has `"id" text not null primary key`;
`jsonb` = model `string[]`/`json`):

- `"oauthClient"`: `clientId text not null unique`. Nullable: `clientSecret`,
  `clientDiscoveryId`, `subjectType`, `name`, `uri`, `icon`, `tos`, `policy`,
  `softwareId`, `softwareVersion`, `softwareStatement`,
  `backchannelLogoutUri`, `tokenEndpointAuthMethod`, `applicationType`,
  `jwks`, `jwksUri`, `referenceId` (text). Nullable `disabled`, `skipConsent`,
  `enableEndSession`, `backchannelLogoutSessionRequired`, `requirePKCE`,
  `dpopBoundAccessTokens` (boolean). Nullable `scopes`,
  `clientCredentialsScopes`, `contacts`, `postLogoutRedirectUris`,
  `grantTypes`, `responseTypes`, `metadata` (jsonb). `redirectUris jsonb not
  null`. `createdAt`/`updatedAt timestamptz` nullable. `userId text
  references "user"("id") on delete cascade` (nullable).
- `"oauthResource"`: `identifier text not null unique`, `name text not null`.
  Nullable: `accessTokenTtl`, `refreshTokenTtl`, `policyVersion` (integer);
  `signingAlgorithm`, `signingKeyId` (text); `allowedScopes`, `customClaims`,
  `metadata` (jsonb); `dpopBoundAccessTokensRequired`, `disabled` (boolean);
  `createdAt`, `updatedAt` (timestamptz).
- `"oauthClientResource"`: `clientId text not null references
  "oauthClient"("clientId") on delete cascade`, `resourceId text not null
  references "oauthResource"("identifier") on delete cascade`, `metadata
  jsonb`, `createdAt timestamptz`.
- `"oauthRefreshToken"`: `token text not null unique`, `clientId text not null
  references "oauthClient"("clientId") on delete cascade`, `sessionId text
  references "session"("id") on delete set null`, `userId text not null
  references "user"("id") on delete cascade`. Nullable: `referenceId`,
  `authorizationCodeId`, `rotationReplayResponse` (text); `resources`,
  `requestedUserInfoClaims`, `confirmation` (jsonb); `revoked`, `rotatedAt`,
  `rotationReplayExpiresAt`, `authTime` (timestamptz). Not null: `expiresAt`,
  `createdAt` (timestamptz) and `scopes jsonb`.
- `"oauthAccessToken"`: `token text not null unique`, `clientId` as above,
  `sessionId` as above, `userId text references "user"("id") on delete
  cascade` (nullable: client-credentials tokens have no user), `refreshId text
  references "oauthRefreshToken"("id") on delete cascade`. Nullable:
  `referenceId`, `authorizationCodeId` (text); `resources`,
  `requestedUserInfoClaims`, `confirmation` (jsonb); `revoked` (timestamptz).
  Not null: `expiresAt`, `createdAt`, `scopes`.
- `"oauthConsent"`: `clientId` not null with the same FK, `userId text
  references "user"("id") on delete cascade` (nullable). Nullable:
  `referenceId` (text); `resources`, `requestedUserInfoClaims` (jsonb). Not
  null: `scopes jsonb`, `createdAt`, `updatedAt`.
- `"oauthClientAssertion"`: `expiresAt timestamptz not null`.
- Indexes, named exactly as the 1.7.29 generator names them, so a later
  better-auth schema check or generator run sees no drift:
  `oauthClient_userId_idx`; `oauthClientResource_clientId_idx`,
  `oauthClientResource_resourceId_idx`, unique
  `oauthClientResource_clientId_resourceId_uidx`; for both token tables
  `<t>_clientId_idx`, `<t>_sessionId_idx`, `<t>_userId_idx`,
  `<t>_authorizationCodeId_idx`; `oauthAccessToken_refreshId_idx`;
  `oauthConsent_clientId_idx`, `oauthConsent_userId_idx`.

`down()` drops exactly those seven tables in reverse FK order. Dropping a
table drops its indexes and constraints with it. `down()` touches no other
object, and uses no `CASCADE` on `DROP TABLE`, so an unexpected dependent
object fails loudly instead of being removed silently.

Deliberate deviations from the plugin model, all in FK `ON DELETE`:
`userId` on `oauthClient`, `oauthRefreshToken`, `oauthAccessToken` and
`oauthConsent` gets an explicit `CASCADE` (the model is silent; the issue and
PRIVACY.md require it). `clientId`/`refreshId` get `CASCADE` (the model is
silent; this matches the generator, see Open questions). `sessionId` gets `SET
NULL`, as the model declares. The schema comparison test encodes these as an
explicit expected-actions table, so any change to them is a visible diff.

### 2. Applying it: tests and one explicit script only

- `tests/helpers/staged-oauth-db.mjs` exports:
  - `createThrowawayDb()`: connects to `DATABASE_URL`'s server, runs `CREATE
    DATABASE "academy_oauth_<random>"`, and returns `{ url, drop }`. The
    `academy_readonly` role is cluster-wide, so the `migrations/` chain applies
    unchanged.
  - `migrateMain(url, direction)`: `migrations/`, table `pgmigrations`.
  - `migrateStaged(url, direction)`: `migrations-staged/oauth/`, table
    `pgmigrations_oauth_staged`, `count: Infinity` on down, with the same
    `singleTransaction` and `advisoryLockMode: "wait"` as `initDb()`.
    The separate migrations table keeps node-pg-migrate's order check on
    `pgmigrations` unaffected.
  - When no `DATABASE_URL` is set or `CREATE DATABASE` is refused, the
    suites skip with that reason. When `process.env.CI` is set, they fail
    instead, so CI can never pass by skipping.
- `scripts/migrate-oauth-staged.mjs up|down`: mirrors `scripts/migrate.mjs`
  but uses the staged directory and table. It exits 1 before connecting if
  `NODE_ENV` or `APP_ENV` is `production`, or if `DATABASE_URL` is unset. It is
  not wired into `package.json` `start`, `migrate`, the Dockerfile or any
  workflow other than the `migrations` CI job. A `migrate:oauth-staged`
  package script alias is acceptable.
- CI `migrations` job: after the existing "Migrate up is idempotent" step, add
  four steps: staged up, staged down, staged up, staged down. Then the existing
  main down runs, which now still has no OAuth table depending on `"user"`.
  This produces the up/down/up log for the PR body.
- `tsconfig.check.json` `include` gains `"migrations-staged/**/*.mjs"`.
  ESLint (`**/*.mjs`) and Prettier already cover the new directory.

### 3. Tests (new files, added to `test:server`)

- `tests/oauth-staged-migration.test.mjs`:
  - up/down/up: on a throwaway DB, main up, then staged up, down and up. After
    each step it asserts the set of `oauth*` tables in `information_schema`
    (seven, zero, seven) and that the `pgmigrations` row count did not change.
    It also asserts that after down every non-OAuth table's column list is
    identical to the snapshot taken before staged up.
  - Schema versus model: imports `oauthProvider` from
    `@better-auth/oauth-provider` (allowed in `tests/`; the T3 guard covers
    `server/` only) and builds it with the task 2 invariants
    (`disableJwtPlugin: true`, plus whatever minimal options 1.7.29's
    constructor requires). It reads `.schema` and maps each field with the
    1.7.29 generator rules listed under Current state. It then compares,
    per table (`modelName ?? key`), against `information_schema.columns`
    (`data_type`, `is_nullable`), `pg_indexes` / `pg_index` (names,
    uniqueness, columns), unique constraints, and `pg_constraint` FKs (target
    table/column, `confdeltype`). It asserts there are no extra or missing
    columns, tables or indexes, and that FK actions equal the explicit
    expected-actions table. The diff it prints on failure is the
    schema-versus-model record for the PR body.
  - Adapter round trip: a test-only `betterAuth({ database: <throwaway pool>,
    plugins: [oauthProvider(...)] })` instance, created and discarded inside
    the test. It never touches `server/auth.mjs`. The test writes one row to
    each table through `(await auth.$context).adapter.create(...)`, including
    `jsonb` arrays, then reads them back unchanged. This proves the `jsonb`
    mapping is what the 1.7.29 Postgres adapter writes.
  - Cascade: inserts users A and B, a session each, then for each user an
    `oauthClient` owned by that user, plus an `oauthConsent`, an
    `oauthRefreshToken` and an `oauthAccessToken` (with `refreshId` and
    `sessionId`) on a client. `DELETE FROM "user" WHERE id = A` succeeds,
    leaves zero A-rows in every OAuth table, and leaves B's rows unchanged in
    count and content. A separate case deletes B's session and asserts that
    B's tokens survive with `sessionId IS NULL`.
  - Hashed storage: `const { hashToken } = getOAuthProviderApi({}, {
    storeTokens: "hashed" })`. The test also runs with `storeTokens` omitted,
    which is the default the task 4 configuration will inherit, and asserts
    both produce the same value. It stores `hashToken(raw, "access_token")` and
    `hashToken(raw, "refresh_token")` as `token` and asserts that the stored
    value differs from `raw`, matches `/^[A-Za-z0-9_-]{43}$/`, is found by
    `WHERE token = hashToken(raw)`, and is not found by `WHERE token = raw`.
    No other column in the token tables is of a token kind (asserted by the
    exact column set from the schema test).
- `tests/oauth-staged-boot-guard.test.mjs`:
  - Boot creates no OAuth table: set `DATABASE_URL` to a fresh throwaway DB,
    import `server/db.mjs`, `await initDb()`, and assert zero tables whose name
    is any of the seven model names (case-insensitive) and no
    `pgmigrations_oauth_staged` table.
  - Static guard: no file in `migrations/` contains any of the seven model
    names. `server/db.mjs` and `scripts/migrate.mjs` do not contain
    `migrations-staged`. No `COPY` line in `Dockerfile` names
    `migrations-staged`, or `.` in the runtime stage.
- Revert matrix (documented in the PR body, each run by hand once):
  - Removing `on delete cascade` from `oauthConsent.userId` turns the cascade
    test and the FK-action comparison red.
  - Copying the staged file into `migrations/` turns the static guard and the
    boot test red.
  - Changing `sessionId` to cascade turns the session case red.
  - Dropping one column or index turns the schema test red.

## Alternatives

- **A boot-time env flag in `initDb()`** (skip OAuth files unless a variable is
  set). This was rejected because it puts the file inside the image and the
  boot path, and the only gate would be one runtime variable. Per CLAUDE.md,
  `env:` blocks have been erased on `action=deploy`, so a flag is weaker than
  the file simply not being shipped. It also changes `server/db.mjs`, which
  this slice should leave alone.
- **Let better-auth generate and apply the schema** (`@better-auth/cli
  migrate` or `getMigrations().runMigrations()`). This was rejected: the
  repository's convention is hand-reviewed node-pg-migrate files
  (`1754607600000_better-auth-schema.mjs`), it would apply at whatever point
  someone runs it, and its FK defaults are implicit rather than stated. The
  generator rules are still used as the oracle in the schema test.
- **Commit the file to `migrations/` with a no-op `up` until activation.** This
  was rejected because node-pg-migrate would record it as applied in
  production, so the real DDL could never run under that name later. It also
  violates the hard constraint in spirit.

## Platform impact

- Runtime: none. No file under `server/`, `migrations/` or the Dockerfile
  changes. The image produced by the next release-please release is
  byte-identical in its migration set, and `initDb()` behaves as before.
- Production database: unchanged. No GitOps change. `academy_readonly` gets
  no new grants (it has no default privileges, so this holds even after
  activation unless granted on purpose).
- CI: the `migrations` job gains four short steps. `test:server` gains two
  files that each create and drop a few throwaway databases on the CI
  Postgres service, which should add only seconds.
- Coordination: #643 also edits the `test:server` list (and possibly
  `tests/helpers/`). Whichever PR merges second rebases. The new helper file
  name is distinct to avoid a content conflict.
- Risks and mitigations:
  - Model drift on a dependency bump. The schema test reads the live installed
    model, so a bump that changes the schema turns CI red until the staged
    file is updated.
  - The `hashToken` access path is a public export but takes `(ctx, opts)`. If
    a future version needs a real `ctx`, the test fails loudly. The fallback is
    to derive the expected value through the round-trip instance's API.
  - Throwaway databases leaking on a crashed test. Names carry the
    `academy_oauth_` prefix, and `drop()` runs in `after()` with `DROP
    DATABASE ... WITH (FORCE)`. The CI service container is disposable anyway.
  - The activation slice has to rename the timestamp if later migrations
    land first (see Open questions in requirements.md).
