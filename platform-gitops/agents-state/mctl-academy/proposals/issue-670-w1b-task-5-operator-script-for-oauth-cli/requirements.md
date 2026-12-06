# Operator script for OAuth client registration (W1b task 5)

## Context

Academy's OAuth authorization server (`@better-auth/oauth-provider` 1.7.29, behind
`ACADEMY_MCP_AUTH`) is configured so that no OAuth client can come into existence
through HTTP. Dynamic Client Registration and CIMD are off
(`server/academy/mcp-auth.mjs:24-25`, `MCP_AUTH_INVARIANTS`), every client-writing
endpoint is rewritten to `/api/auth/__blocked__` (`server/academy/mcp-auth.mjs:59-85`,
`server/auth.mjs:413-422`), and signed-in sessions are denied client management by
the provider's own privilege hooks (`server/academy/mcp-auth.mjs:179`). The
accepted #637 plan (gitops `proposals/issue-637-.../design.md:72`, deferred task 5 in
`tasks.md:32`) says clients are created only by a server-side operator script
`scripts/oauth-client.mjs`. That script does not exist on main
(`b6d28de209fdd5dac9c97779b6e2e2c63612d13c`), so today the only clients that exist
are rows the tests insert by hand (`tests/helpers/mcp-oauth-flow.mjs:25-36`).

This proposal specifies `scripts/oauth-client.mjs create|disable|list`. It is a
prerequisite of any pilot, but it activates nothing. It adds no HTTP route, no
migration and no flag change. It registers no real client, and all its tests use
synthetic data on throwaway databases. `ACADEMY_MCP` and `ACADEMY_MCP_AUTH` stay
off everywhere.

## User stories

- AS the Academy operator I WANT to register one public MCP client with an exact
  redirect URI allow-list, from a shell inside the application's own environment,
  SO THAT a later, separately approved pilot can connect a named MCP host without
  opening any client-writing HTTP route.
- AS the Academy operator I WANT to disable a client so that every consent, code,
  access token and refresh token of it stops working at once, SO THAT a
  compromised or retired client is cut off for every learner.
- AS the Academy operator I WANT to list clients without any secret, token, hash
  or learner identifier in the output, SO THAT I can audit the registry safely
  where the output may be copied into an issue.
- AS a learner I WANT a client to receive only `academy:progress.read` (and
  `offline_access` when I consent to it), bound to the `/mcp/me` resource, SO THAT
  connecting an MCP host exposes nothing beyond read-only progress.
- AS a reviewer I WANT synthetic tests that prove a script-created client works end
  to end, and that a disabled one is refused, SO THAT the contract is shown and not
  assumed.

## Acceptance criteria (EARS)

### Create

- WHEN the operator runs `create` with a valid spec THE SYSTEM SHALL insert, in one
  transaction, exactly one `oauthClient` row with `tokenEndpointAuthMethod = 'none'`,
  `clientSecret` NULL, `requirePKCE = true`, `skipConsent = false`,
  `scopes = ["academy:progress.read","offline_access"]`,
  `grantTypes = ["authorization_code","refresh_token"]`, `responseTypes = ["code"]`,
  `contacts` NULL, `userId` NULL, and exactly one `oauthClientResource` row linking
  it to the canonical `${PUBLIC_BASE_URL}/mcp/me` resource.
- THE SYSTEM SHALL take the scopes, the token endpoint auth method and the PKCE
  requirement from `MCP_AUTH_INVARIANTS` (`server/academy/mcp-auth.mjs`), never from
  a CLI argument or a new literal.
- IF a redirect URI is not an exact, absolute URI from the allowed classes (an
  `http` loopback URI on `127.0.0.1`, `[::1]` or `localhost` with an explicit port
  and a path; or an `https` URI listed verbatim in the script's allow-list, which
  initially holds only `https://claude.ai/api/mcp/auth_callback`) THEN THE SYSTEM
  SHALL refuse the whole command and write nothing.
- IF a redirect URI carries a query, a fragment, userinfo, a wildcard, or does not
  survive `new URL(u).href === u`, THEN THE SYSTEM SHALL refuse it.
- IF one client's redirect URIs mix the loopback class and the https class THEN THE
  SYSTEM SHALL refuse the command (one client per MCP host kind).
- IF the canonical resource is absent from `oauthResource`, or `oauthResource` holds
  any other identifier, THEN THE SYSTEM SHALL refuse `create` and SHALL NOT seed or
  modify `oauthResource`.
- WHEN `create` is repeated with a `client_id` whose stored row matches the
  requested spec exactly THE SYSTEM SHALL write nothing and exit 0, reporting
  `unchanged`.
- IF `create` names an existing `client_id` with a different spec, or a disabled
  one, THEN THE SYSTEM SHALL write nothing and exit non-zero. A disabled
  `client_id` is never re-enabled or reused.
- IF `create` names a `client_id` that has no `oauthClient` row but has rows in
  `academy_oauth_pair_fence` (an earlier deleted client) THEN THE SYSTEM SHALL
  refuse it (`docs/mcp-oauth-request-fence.md` known case 4).
- THE SYSTEM SHALL accept no contact, e-mail, logo, terms, policy, software
  statement, JWKS or secret input. The only free-text client metadata is `name`
  (required) and an optional `https` product `uri`.

### Disable

- WHEN the operator runs `disable` for an existing client THE SYSTEM SHALL first
  commit `disabled = true` on its row, then, for every learner who has any consent,
  grant-ledger, access, refresh or pair-fence row with that client, run the same
  one-transaction revocation as `DELETE /api/account/connections/:clientId`
  (`academy_oauth_lock_pair`, consent delete, `academy_oauth_revoke_pair`,
  `academy_oauth_fence_bump`), retrying a pair once on `40P01`/`40001`.
- WHEN the sweep finishes THE SYSTEM SHALL count the client's remaining consent,
  `academy_oauth_grant`, `oauthAccessToken`, `oauthRefreshToken` and authorization
  code rows. IF any count is non-zero after three sweeps THEN THE SYSTEM SHALL exit
  non-zero and print the counts.
- WHEN a client is disabled THE SYSTEM SHALL answer `/mcp/me` with 401 for every
  access token issued to it, refuse its refresh tokens at `/oauth2/token`, and issue
  no new code for it.
- WHEN `disable` is repeated for an already disabled client THE SYSTEM SHALL sweep
  again and exit 0. This is the re-run the operator does after the 600 s signed
  consent query window (D1 in `docs/mcp-oauth-request-fence.md`).
- THE SYSTEM SHALL never delete an `oauthClient` row.

### List

- WHEN the operator runs `list` THE SYSTEM SHALL print, per client: `clientId`,
  `name`, `uri`, `redirectUris`, `scopes`, `disabled`, `createdAt`, `updatedAt`,
  the audit fields of this proposal, and aggregate counts of consenting learners and
  live access/refresh rows.
- THE SYSTEM SHALL NOT print any token, token hash, code, secret, `DATABASE_URL`,
  user id, session id, learner name or e-mail, in `list` or in any other command or
  error path.

### Operation, audit and isolation

- THE SYSTEM SHALL read the database connection only from the `DATABASE_URL`
  environment variable, which already exists in the application pod. It SHALL have
  no CLI option for a connection string or a credential.
- IF a database error occurs THEN THE SYSTEM SHALL print only its SQLSTATE and
  constraint name, never the driver message, DETAIL or parameters.
- WHEN `create` or `disable` writes THE SYSTEM SHALL record `actor` (a required
  operator handle matching `^[a-z0-9][a-z0-9._-]{0,63}$`, so no e-mail address),
  the timestamp, the script version and, for `disable`, a single-line reason of at
  most 200 characters, in the client row's audit record. It SHALL print a one-line
  JSON receipt of the same facts to stdout.
- IF the connected database lacks any object the script depends on (the seven
  provider tables, `academy_oauth_grant`, `academy_oauth_pair_fence`,
  `academy_oauth_lock_pair`, `academy_oauth_revoke_pair`, `academy_oauth_fence_bump`)
  THEN THE SYSTEM SHALL refuse every command before writing.
- WHILE `ACADEMY_MCP_AUTH` is off or on THE SYSTEM SHALL expose no new HTTP route:
  the endpoint inventory (`tests/fixtures/oauth-provider-endpoints.json`) and
  `blockedAuthPaths`/`blockedAuthPrefixes` stay unchanged. The script imports
  neither `server/auth.mjs` nor `server/app.mjs`, and the client-writing module is
  imported by nothing under `server/`.
- `create --dry-run` SHALL validate and print the row it would write without
  opening a write transaction.

## Out of scope

- Registering any real client, in any environment. Running the script against
  production. Enabling `ACADEMY_MCP` or `ACADEMY_MCP_AUTH`. Release, deploy, merge.
- A migration of any kind, including an audit table or a database-level
  "disabled client" trigger (recorded as alternatives in design.md).
- Re-enabling, editing or deleting a client. Rotating a client id (create a new
  one and disable the old one).
- Confidential clients, client secrets, `client_credentials`, JWKS, DCR, CIMD.
- The consent page (W1b task 6) and the G1b-B6 ledger cleanup.
- Files owned by PR #668 / #667 (`scripts/migrate.mjs`, `server/app.mjs`,
  `server/db.mjs`, `server/academy/mcp-me.mjs`, `server/academy/progress-tool.mjs`,
  `migrations/1755500000000_*`).
- Marketplace or connector-directory submission of any kind.

## Open questions

1. **Exact redirect URI strings of the first host.** The issue names a fixed-port
   loopback URI for Claude Code and `https://claude.ai/api/mcp/auth_callback` for
   the Claude web connector. The exact Claude Code callback (host `localhost` or
   `127.0.0.1`, the path, and how a fixed port is chosen) and whether both hosts
   accept a pre-registered `client_id` and send RFC 8707 `resource` were not
   verified in this run. Without `resource`, `academyMcpResourcePlugin` answers
   `invalid_target` (`server/academy/mcp-resource.mjs:66-71`). This needs
   verification against the hosts' current documentation in the pilot proposal.
   The script takes the URI as operator input under the policy above, so nothing
   here hard-codes a guess beyond the one https allow-list entry the issue gives.
2. **The "output notes in #634 comment"** that the issue cites for the first MCP
   client could not be found among the #634 comments read in this run. The
   proposal recommends Claude Code (loopback) as the first client (design.md,
   "First client") and needs the owner to confirm it.
3. **How the operator obtains a shell with `DATABASE_URL`.** Deployment is MCP-only
   (CLAUDE.md "Deployment"), and no exec tool was found in the mctl tool set. The
   script's design assumes `node scripts/oauth-client.mjs` runs inside the
   application container (the image ships `scripts/`, as `scripts/migrate.mjs`
   shows). The exec path is a platform decision for the pilot.
   Amendment 2026-12-02: this PR runs nothing against a deployed database (tasks.md
   scope guard). A later pilot step that writes to the production database is a
   production mutation and needs its own owner decision before it is run: who runs it,
   by which approved mechanism, and that the JSON receipt is pasted into the pilot
   issue. No such step is authorized by this proposal.
4. **Whether `oauthClient.metadata` is ever returned by `/oauth2/public-client`,
   `/oauth2/public-client-prelogin` or `/oauth2/get-client`** (all unblocked in the
   inventory). The provider dist was not installed in this clone, so this was not
   read. Test T9 pins it. If it is returned, the audit record moves out of
   `metadata` (design.md, Alternatives B).
   Amendment 2026-12-02: read in `@better-auth/oauth-provider` 1.7.29: the provider
   parses `client.metadata` (`parseClientMetadata`) in token issuance, and
   `/oauth2/get-client`, `/oauth2/public-client` (GET, session) and
   `/oauth2/public-client-prelogin` (POST) are unblocked. T9 stays mandatory and must
   assert that the audit keys are absent from all three responses and from issued
   token claims.
5. **Whether the provider's `/oauth2/consent` and `/oauth2/token` (refresh grant)
   check `disabled`** was not read in source. Only `/oauth2/authorize` is proven
   (`tests/academy-mcp-auth-provider.test.mjs:411-423`). Tests T6/T7 pin both. The
   bearer refuses disabled clients regardless (`server/academy/bearer.mjs:59`).

   Amendment 2026-12-02: in 1.7.29 the token endpoint calls `validateClientCredentials`
   for `authorization_code` and `refresh_token`, which throws `invalid_client` when
   `client.disabled` (resource-challenge `validateClientCredentials`, authorize
   chunk lines ~2330 and ~2484). `/oauth2/consent` was not found to check `disabled`
   itself; T6 must pin it with a test that is red first. The 600 s residual and the
   re-run after `rerun_after` stay as designed.
