# W1b task 3: staged OAuth provider tables migration, kept out of the boot path

## Context

Issue #642 (child of #637 / epic #634) asks for the database tables that
`@better-auth/oauth-provider` 1.7.29 needs, written as a hand-made
node-pg-migrate migration. It must not be applied to production in this slice.
Today `server/db.mjs` `initDb()` runs every file in `migrations/` at pod boot,
and `scripts/migrate.mjs` and the Dockerfile (`COPY migrations ./migrations`)
use that same directory. So a file dropped into `migrations/` would be applied
to the live `labs` database by the next release-please release. The migration
therefore lives in a separate staged directory. Only tests and an explicit,
production-refusing script apply it. Moving it into `migrations/` belongs to a
later, separately approved activation slice.

The installed 1.7.29 package (`dist/authorize-*.mjs`, `const schema`) declares
seven models, not four: `oauthClient`, `oauthResource`, `oauthClientResource`,
`oauthRefreshToken`, `oauthAccessToken`, `oauthConsent` and
`oauthClientAssertion`. The token and consent `userId` references declare no
`onDelete`. `DELETE /api/account` (`server/routes/account.mjs`) relies on
database cascades to erase a user's data (PRIVACY.md), so the migration states
`ON DELETE CASCADE` on every `userId` FK and `ON DELETE SET NULL` on every
`sessionId` FK. The plugin's default token storage is `storeTokens: "hashed"`
(SHA-256, base64url, no padding). The `token` column therefore holds a hash,
never the bearer value.

## User stories

- AS the maintainer I WANT the OAuth provider schema written, reviewed and
  tested now SO THAT task 4 (provider registration) starts from a proven schema
  instead of an unreviewed generator run.
- AS the maintainer I WANT a mechanical guarantee that this schema cannot reach
  production by merging this PR SO THAT the next release stays runtime-inert.
- AS a learner who deletes their account I WANT every OAuth consent, client
  and token row tied to me removed by the same cascade SO THAT PRIVACY.md's
  deletion promise still holds once OAuth is activated.
- AS a security reviewer I WANT proof that the stored token column holds the
  plugin's hash of the token SO THAT a database read never yields a usable
  bearer token.

## Acceptance criteria (EARS)

- WHEN `initDb()` runs against an empty database THE SYSTEM SHALL create no
  table whose name matches any of the seven OAuth provider model names.
- WHILE the staged migration is not activated THE SYSTEM SHALL keep it in
  `migrations-staged/oauth/`, outside `migrations/`, outside the
  `scripts/migrate.mjs` directory and outside every Dockerfile `COPY`.
- IF any file under `migrations/` creates or references an OAuth provider table
  THEN the static guard test SHALL fail.
- WHEN the staged migration is applied up, then down, then up on a throwaway
  Postgres database that already holds the `migrations/` schema THE SYSTEM
  SHALL succeed each time and record the staged run in its own migrations table
  (`pgmigrations_oauth_staged`), leaving `pgmigrations` untouched.
- WHEN the staged migration is applied down THE SYSTEM SHALL drop exactly the
  seven OAuth tables and their indexes, and SHALL leave every pre-existing
  table, column and row unchanged.
- WHEN the staged schema is introspected THE SYSTEM SHALL match the model
  returned by `oauthProvider(...).schema` from the installed 1.7.29 package for
  every table, column, Postgres type, nullability, single-column unique,
  composite unique index and non-unique index. It SHALL differ only in the
  documented FK `ON DELETE` actions.
- WHEN a `"user"` row with live `oauthConsent`, `oauthClient`,
  `oauthAccessToken` and `oauthRefreshToken` rows is deleted with
  `DELETE FROM "user"` THE SYSTEM SHALL succeed and remove exactly that user's
  rows. A second user's rows SHALL remain.
- WHEN a `"session"` row referenced by an access or refresh token is deleted
  THE SYSTEM SHALL keep the token row and set its `sessionId` to NULL.
- WHEN a token is stored the way the plugin stores it (its exported
  `getOAuthProviderApi(...).hashToken`, which uses the default `"hashed"`
  storage) THE SYSTEM SHALL persist a value that differs from the raw token.
  The row SHALL be found by the hash and not by the raw value.
- IF `scripts/migrate-oauth-staged.mjs` runs with `NODE_ENV=production` or
  `APP_ENV=production` THEN THE SYSTEM SHALL exit non-zero before connecting to
  the database.
- WHILE this slice is merged THE SYSTEM SHALL NOT import
  `@better-auth/oauth-provider` from any file under `server/`. The existing T3
  guard in `tests/academy-mcp-auth.test.mjs` SHALL stay green.
- WHEN the PR is opened THE SYSTEM SHALL pass `format:check`, `lint`,
  `typecheck`, `test:content`, `test:server` and the CI `migrations` job.

## Out of scope

- Registering or configuring `oauthProvider` in `server/auth.mjs` (task 4),
  and any route, client registration, consent UI or token issuance.
- Setting `ACADEMY_MCP` or `ACADEMY_MCP_AUTH` anywhere.
- Moving the staged migration into `migrations/` (the activation slice).
- Any GitOps change, production database change, or grant to
  `academy_readonly` on the new tables.
- Tasks 4-8 and 10-13 of #637, and #643 (task 9) apart from rebase
  coordination.

## Open questions

- FK action on `clientId` (to `oauthClient.clientId`) and on
  `oauthAccessToken.refreshId` (to `oauthRefreshToken.id`): the model declares
  none, and better-auth 1.7.29's own generator
  (`better-auth/dist/db/get-migration.mjs`,
  `onDelete(field.references.onDelete || "cascade")`) emits `CASCADE`. The
  proposal follows the generator (`CASCADE`). The user cascade is unaffected
  either way. A reviewer may prefer `RESTRICT` for client deletion.
- Model `defaultValue`s (`disabled=false`, `clientCredentialsScopes=[]`,
  `dpopBoundAccessTokens=false`, `policyVersion=1`, and others) are applied by
  the adapter at write time. The generator's create-table path emits no DB
  default for them. The proposal follows the generator, so there is no DB
  default. Adding DB defaults would be harmless but would diverge from the
  oracle.
- The staged file name carries timestamp `1755200000000`. If #643 or another
  PR adds a later migration to `migrations/` first, node-pg-migrate's order
  check means the activation slice must rename the file to a timestamp later
  than the newest applied one. That is recorded for the activation slice and
  is not solved here.
- The tests need a Postgres role that may run `CREATE DATABASE`, which the CI
  superuser can. Running them locally without that privilege skips them with a
  clear reason and does not pass them silently.
