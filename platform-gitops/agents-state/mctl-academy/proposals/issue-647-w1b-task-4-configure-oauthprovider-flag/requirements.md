# W1b task 4: flag-gated oauthProvider configuration and activation of the OAuth tables migration

## Context

Issue #647 (child of #637, epic #634) asks for one slice with two parts. Part 1
moves the OAuth provider schema out of staging. It was merged dormant in #644 and
released in 0.1.103 as `migrations-staged/oauth/1755200000000_oauth-provider-schema.mjs`.
After the move it sits in `migrations/`, so `initDb()` applies it at pod boot.
The staging-only tooling and guards are replaced by guards that fit the active
state. Part 2 is W1b task 4: it registers `@better-auth/oauth-provider`
(pinned 1.7.29) in `server/auth.mjs`, but only when `ACADEMY_MCP_AUTH=on`. The
configuration is the narrow one designed in #637: opaque tokens, no DCR or
CIMD, public PKCE-S256 clients, one resource `${PUBLIC_BASE_URL}/mcp/me`, one
data scope `academy:progress.read` plus the protocol scope `offline_access`, a
15-minute access TTL, and 30-day refresh tokens that rotate on every use.

Amendment 2026-11-29 (operator review of mctl-academy#648, owner decision):
`@better-auth/oauth-provider` 1.7.29 issues a refresh token only when
`offline_access` is granted. The original text forbade that scope, so clients
would have had to re-authorize every 15 minutes. `offline_access` is now
allowed; `openid`, `profile` and `email` stay forbidden. The rollback text is
also corrected: node-pg-migrate does not refuse a run that lacks the file of an
applied migration.

This matters because every later W1b task (personal `/mcp/me` transport,
bearer verifier, consent page, revocation UI) depends on real tables and a
configured AS. With the flag off, production must behave exactly as before,
apart from seven new empty tables. No flag is turned on and nothing changes in
GitOps. No client is registered and no token is issued in any deployed
environment.

## User stories

- AS the Academy maintainer I WANT the OAuth tables created by the normal boot migration chain SO THAT later W1b tasks build on a schema that production already has, without a second migration mechanism.
- AS the Academy maintainer I WANT `oauthProvider` configured behind `ACADEMY_MCP_AUTH` SO THAT the AS can be proven in tests while production stays unchanged.
- AS a learner I WANT my account deletion to remove every OAuth row tied to me SO THAT PRIVACY.md's deletion promise keeps holding once grants can exist.
- AS a privacy reviewer I WANT the OAuth client table unable to store `contacts`, and the read-only dashboard role unable to read any OAuth table, SO THAT no unlisted personal data or token hash leaks through either path.

## Acceptance criteria (EARS)

Migration activation

- WHEN a pod running a release that contains this slice boots against a database whose `pgmigrations` lists exactly the six current migrations THE SYSTEM SHALL apply `migrations/1755200000000_oauth-provider-schema.mjs` inside `initDb()`'s single-transaction runner. It SHALL create exactly the seven tables `oauthClient`, `oauthResource`, `oauthClientResource`, `oauthRefreshToken`, `oauthAccessToken`, `oauthConsent` and `oauthClientAssertion`, and leave every column of every existing table unchanged.
- WHEN that migration has been applied THE SYSTEM SHALL record it as one row in `pgmigrations` and SHALL NOT create `pgmigrations_oauth_staged`.
- WHEN `node scripts/migrate.mjs down` is run deliberately THE SYSTEM SHALL drop exactly the seven OAuth tables and leave every other table unchanged. It SHALL NOT run the down migration at boot.
- WHILE the migration is applied THE SYSTEM SHALL keep the schema of the seven tables equal to the installed `@better-auth/oauth-provider` 1.7.29 model: columns, types, nullability, unique columns, indexes and the explicit FK table.
- WHILE the migration is applied THE SYSTEM SHALL refuse, through `CHECK` constraints on `oauthClient`, any row whose `contacts` is not NULL, whose `tokenEndpointAuthMethod` is not `'none'`, or whose `clientSecret` is not NULL.
- WHILE the migration is applied THE SYSTEM SHALL grant `academy_readonly` no table-level or column-level privilege on any of the seven tables. The migration SHALL revoke all privileges on them from `academy_readonly` and `PUBLIC` explicitly.
- WHEN a user row is deleted (`DELETE /api/account`) THE SYSTEM SHALL remove that user's `oauthClient` (owner), `oauthConsent`, `oauthAccessToken` and `oauthRefreshToken` rows by FK cascade, and leave other users' rows intact.
- IF `migrations-staged/`, `scripts/migrate-oauth-staged.mjs`, the `migrate:oauth-staged*` package scripts or the CI steps that call them still exist THEN the static guard test SHALL fail.
- IF any file in `migrations/` inserts into a table whose name starts with `oauth` THEN the static guard test SHALL fail, so that no migration registers a client or a resource.

Provider configuration

- WHILE `ACADEMY_MCP_AUTH` is not exactly `on` THE SYSTEM SHALL pass `betterAuth` a `plugins` array whose fingerprint equals the committed base fixture `tests/fixtures/auth-options-fingerprint.json`, and SHALL serve 404, or the same answer as an unknown `/api/auth` path, on every `PROBE_PATHS` entry, `/mcp` and `/mcp/me` included, exactly as today.
- WHEN `ACADEMY_MCP_AUTH=on` and the configuration validates THE SYSTEM SHALL register exactly one `oauthProvider` plugin, after the existing plugins. Its options SHALL come only from `MCP_AUTH_INVARIANTS` and the validated `mcpAuth.config`: `disableJwtPlugin: true`, `allowDynamicClientRegistration: false`, `storeTokens: "hashed"` stated explicitly, scopes exactly `["academy:progress.read", "offline_access"]`, the resource exactly `${PUBLIC_BASE_URL}/mcp/me`, access-token TTL 900 s, refresh-token TTL 2,592,000 s.
- WHEN the AS metadata is requested with the flag on THE SYSTEM SHALL advertise `code_challenge_methods_supported` equal to `["S256"]`, omit `registration_endpoint`, report `authorization_response_iss_parameter_supported: true`, and list exactly the scopes `academy:progress.read` and `offline_access`. It SHALL NOT list `openid`, `profile` or `email`.
- IF an authorization or token request names a resource other than `${PUBLIC_BASE_URL}/mcp/me`, or a scope other than `academy:progress.read` and `offline_access`, THEN THE SYSTEM SHALL reject it with an OAuth error (`invalid_target` / `invalid_scope`) and issue no code or token.
- IF an authorization request carries no `code_challenge`, uses `code_challenge_method=plain`, or names a `redirect_uri` that is not byte-equal to a registered one THEN THE SYSTEM SHALL reject it.
- WHEN a token is issued in a flag-on test THE SYSTEM SHALL store only the plugin's hash in `oauthAccessToken.token` and `oauthRefreshToken.token`, never the bearer value.
- WHEN a code flow that was granted `offline_access` completes in a flag-on test THE SYSTEM SHALL return a refresh token that expires 2,592,000 s after issue. Without `offline_access` it SHALL return none.
- IF an already rotated refresh token is presented again THEN THE SYSTEM SHALL answer `invalid_grant` and issue no token.
- WHEN a refresh token is used in a flag-on test THE SYSTEM SHALL issue a new refresh token and mark the used one rotated.
- WHILE the flag is on THE SYSTEM SHALL answer any HTTP route of the plugin that creates, updates or registers a client with the same status as an unknown `/api/auth` path, so that clients exist only through server-side code.
- WHILE the flag is on THE SYSTEM SHALL still mount no `/mcp/me` route and no root `/.well-known/*` route, and `/mcp` SHALL still refuse `Authorization` and `Cookie`.

Process

- THE SYSTEM SHALL NOT change any file under mctl-gitops, and SHALL NOT turn `ACADEMY_MCP_AUTH` or `ACADEMY_MCP` on in any deployed environment.
- THE pull request SHALL use `Refs #637, #634` only, carry the revert matrix in its body, and pass `format:check`, `lint`, `typecheck` and the full `test:server` list.

## Out of scope

- W1b tasks 5-8 and 10-13: the `/mcp/me` transport, the root well-known routes (PRM, RFC 8414 location), the bearer verifier, `academy_get_progress`, the consent page in the Vue client, the operator client script (`scripts/oauth-client.mjs`), the "Connected apps" revocation UI, and the PRIVACY.md "Connected MCP apps" row that is a precondition of G1b-issue.
- Registering any OAuth client or resource row in any deployed environment.
- Any GitOps, Vault or `secret_env_vars` change, and any deploy.
- Installing `@better-auth/cimd`.
- Grants to `academy_readonly` on the new tables. None are given.

## Open questions

- Option names in `@better-auth/oauth-provider` 1.7.29 (`accessTokenExpiresIn`, `refreshTokenExpiresIn`, `scopes`, `validAudiences` or a resource registry, `storeTokens`, the PKCE and client-creation switches) could not be read here, because the clone has no `node_modules`. The implementer must map each requirement above onto the real option. If an option does not exist, a test must prove the behaviour holds by default. If the RFC 8707 resource exists only as an `oauthResource` row, tests seed it, and seeding in a deployed environment is deferred to the operator-script task. No migration inserts it.
- The 1.7.29 plugin requires `loginPage` and `consentPage`. The consent page belongs to a later task. This proposal sets them to `/login` and `/oauth/consent`, constants in `MCP_AUTH_INVARIANTS`. They are unreachable while the flag is off. Confirm the paths with the consent-page task.
- The production `pgmigrations` contents could not be queried. The order check assumes they equal the six files in `migrations/` at 0.1.103, which the boot chain implies. The "rename the timestamp" step is therefore a no-op: `1755200000000` is already after `1755100000000`.
- The `mctl-academy-secrets` Vault contents were not observable. The claim "no flag is on anywhere" rests on `values.yaml`, whose plain `env` has no `ACADEMY_MCP*`, and on the issue owner's statement. Before release, the maintainer should confirm that neither `ACADEMY_MCP` nor `ACADEMY_MCP_AUTH` is set in the secret.
- Resolved 2026-11-29: rolling back from this release needs only the image rollback to 0.1.103. The down migration is optional (see design, Platform impact), so no production path for running it is required before release.
