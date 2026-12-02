# Design: issue-670-w1b-task-5-operator-script-for-oauth-cli

## Current state

Baseline: `mctlhq/mctl-academy` main at `b6d28de209fdd5dac9c97779b6e2e2c63612d13c`
(the merge of #663, the #661 request fence).

**Registration policy.** `MCP_AUTH_INVARIANTS` (`server/academy/mcp-auth.mjs:21-86`)
freezes `allowDynamicClientRegistration: false` and `cimd: false` (:24-25), scopes
`["academy:progress.read","offline_access"]` (:29), `codeChallengeMethods: ["S256"]`,
`tokenEndpointAuthMethods: ["none"]` (:50), `sessionClientManagement: false` (:55),
and the blocked client-writing paths (`/oauth2/register`, `/oauth2/create-client`,
`/oauth2/update-client`, `/oauth2/delete-client`, rotate-secret, rotate-keys, plus
the `/admin/oauth2/` prefix, :59-85). `handleAuthRequest` rewrites those paths to
`/api/auth/__blocked__` when the flag is on (`server/auth.mjs:413-422`).
`mcpAuthProviderOptions` wires `clientPrivileges: async () => false` (:179). The
file's header comment (:6-8) says later tasks must take their values from the
invariants, never from new literals. `tests/academy-mcp-auth-provider.test.mjs`
T16 (:43-60) pins the endpoint inventory against
`tests/fixtures/oauth-provider-endpoints.json`, and T20/T21 (:336-383) prove a
session cannot write clients.

**Schema.** `migrations/1755200000000_oauth-provider-schema.mjs` creates
`oauthClient` (:27-64) with CHECK constraints `oauthClient_contacts_absent`,
`oauthClient_public_only` (`tokenEndpointAuthMethod = 'none'`) and
`oauthClient_no_secret` (:181-183), plus `oauthClientResource` with an FK to
`oauthResource.identifier` (:86-92). The provider seeds exactly one `oauthResource`,
`${PUBLIC_BASE_URL}/mcp/me` (`tests/academy-mcp-auth-provider.test.mjs:264-269`).
The comment at :16-20 already describes `name`/`uri`/`icon` as "operator-set,
non-personal client metadata". There is no audit table.

**Resource gate.** `academyMcpResourcePlugin` refuses `/oauth2/authorize` and
`/oauth2/token` with 400 `invalid_target` unless `resource` equals the canonical
`/mcp/me` resource (`server/academy/mcp-resource.mjs:60-77`).

**Revocation and fence.** `migrations/1755300000000_oauth-revocation.mjs` adds the
grant ledger `academy_oauth_grant`, `academy_oauth_revoke_pair(user, client)`, and
consent-delete/narrow triggers that revoke a pair's codes and tokens.
`migrations/1755400000000_oauth-request-fence.mjs` adds
`academy_oauth_lock_pair` (:79-89), `academy_oauth_fence_bump` (:113-129) and
`academy_oauth_pair_fence`. Its rows of a deleted client survive, so "a client
re-created under the same id inherits the history" (:271-273). The connections route
does a one-transaction revocation per pair in `revokeOnce`
(`server/routes/account-connections.mjs:34-60`: lock pair, delete consent,
revoke_pair, fence_bump) and retries once on `40P01`/`40001` (:107-120). The
manual-removal rule in `docs/mcp-oauth-request-fence.md` ("Manual removal of a
consent") prescribes exactly that sequence for operators. `fence_bump` needs
`EXECUTE` on `pg_control_system()` (same doc, "Before a release").

**Disabled clients today.** The bearer verifier joins
`oauthClient c ... AND c.disabled IS NOT TRUE` (`server/academy/bearer.mjs:59`), so
a disabled client's access token is refused on the next call (proved by
`tests/academy-mcp-auth-bearer.test.mjs:270-271` and
`tests/academy-mcp-progress.test.mjs:436-452`). The provider issues no code for a
disabled client (`tests/academy-mcp-auth-provider.test.mjs:411-423`). Whether its
consent and refresh-grant endpoints check `disabled` is not proven by any test.

**How clients come into being today.** Only tests insert them, by SQL:
`makeFlow().createClient` (`tests/helpers/mcp-oauth-flow.mjs:25-36`) writes an
`oauthClient` row (`tokenEndpointAuthMethod 'none'`, `requirePKCE true`, scopes,
grant/response types) and an `oauthClientResource` row. `fullFlow` (:97-127) then runs
authorize, consent and token with `REDIRECT = "http://127.0.0.1:9/cb"`. No
`scripts/oauth-client.mjs` exists (`ls scripts/`). `scripts/migrate.mjs` is the
existing pattern for an in-image operator script: it reads `DATABASE_URL` from the
environment, uses `dbSslConfig`, and prints only `err.message` on failure.

**Plan context.** The accepted #637 design (gitops
`agents-state/mctl-academy/proposals/issue-637-w1b-investigation-personal-oauth-and-rea/design.md:66-72`)
requires public clients, PKCE S256 and exact redirect match, and "clients are created
only by an operator script (`scripts/oauth-client.mjs create|disable`) ... W1b-impl
tests use synthetic clients, and no deployed client is created". The #634 G1b
checklist (issue body) has B3, B4 and B5 closed, and B1/B2 (#667, PR #668), B6 (ledger
cleanup) and the sign-out deadlock (#666) open. This proposal closes none of those.
It does not depend on them for its synthetic tests, but a pilot does.

**Deployed state checked:**
- `mctl_get_service_status(labs, mctl-academy)`: Argo CD `Healthy`/`Synced`, image
  `0.1.107`, host `academy.mctl.ai`, `hasDatabase: true`.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`: `image.tag "0.1.107"`
  (digest `sha256:db2744...`). Plain `env:` holds only `APP_ENV: production` and
  `MCTL_ACADEMY_STATS_ADMINS`. Neither `ACADEMY_MCP` nor `ACADEMY_MCP_AUTH` is a plain
  env var. `secret_env_vars` live in Vault and could not be observed, so the flags'
  absence there is **not observed**, only unconfirmed.
- Amendment 2026-12-02 (independent review): release 0.1.108 containing #663 is LIVE
  (pod config digest verified against the tag; boot log shows
  `1755400000000_oauth-request-fence (UP)` once). Read-only production check on
  PostgreSQL 17.11 (owner-approved, `READ ONLY` transaction): `academy_oauth_grant`,
  `academy_oauth_pair_fence`, the `academy_oauth_*` functions and 11 custom triggers
  exist, `has_function_privilege(<app role>, 'pg_control_system()', 'execute')` is
  true, and `oauthConsent`, `oauthAccessToken`, `oauthRefreshToken` hold 0 rows. The
  preflight below therefore passes on production today and still refuses on any older
  schema (a rolled-back image, a restored database, a throwaway database without the
  fence migration).
- PR #668 (open, owned elsewhere) touches `scripts/migrate.mjs`, `server/app.mjs`,
  `server/db.mjs`, `server/academy/mcp-me.mjs`, `server/academy/progress-tool.mjs` and
  adds `migrations/1755500000000_attempts-user-question-latest-index.mjs`. This
  design touches none of them.

## Proposed solution

Four new files and one behaviour-preserving extraction. No migration, no route, no
flag, no dependency.

### 1. `server/academy/oauth-client-policy.mjs` (pure)

No I/O and no better-auth import, in the same style as `mcp-auth.mjs`.

- `CLIENT_ID_RE = /^[a-z0-9][a-z0-9-]{2,62}$/`: operator-chosen, stable, and inside
  the connections route's `CLIENT_ID_RE`, so every created client can be revoked
  there.
- `HTTPS_REDIRECT_ALLOWLIST = Object.freeze(["https://claude.ai/api/mcp/auth_callback"])`.
  An entry is added only by a reviewed PR.
- `classifyRedirectUri(u)` returns `"loopback" | "https" | { problem }`.
  - Common rules: absolute; `new URL(u).href === u` (normalised, so an exact-match
    comparison at the provider cannot be skewed); no userinfo, query, fragment or
    `*`; length at most 512.
  - `loopback`: scheme `http:`, hostname exactly `127.0.0.1`, `[::1]` or `localhost`,
    an explicit port in 1-65535, and a non-empty path. The port is fixed: the
    provider matches exactly, and a fixed port is what the issue asks for. RFC 8252
    §7.3 any-port matching is not offered.
  - `https`: the string is a member of `HTTPS_REDIRECT_ALLOWLIST`.
- `validateCreateSpec({ clientId, name, uri, redirectUris, actor }, { resource })`
  returns `{ problem }` or `{ row, link, specDigest }`:
  - 1-8 distinct redirect URIs, all of one class;
  - `name`: 1-80 characters, no control characters;
  - `uri`: optional, `https:` only, normalised;
  - `actor`: `^[a-z0-9][a-z0-9._-]{0,63}$`, so no `@` and no e-mail;
  - `row` takes `scopes`, `tokenEndpointAuthMethod` and PKCE from
    `MCP_AUTH_INVARIANTS` (`scopes`, `tokenEndpointAuthMethods[0]`; `requirePKCE: true`
    because `codeChallengeMethods` is `["S256"]`), with `skipConsent false`,
    `grantTypes ["authorization_code","refresh_token"]`, `responseTypes ["code"]`,
    `applicationType` `"native"` for loopback and `"web"` for https, and every other
    column NULL (`clientSecret`, `contacts`, `icon`, `tos`, `policy`, `jwks`,
    `jwksUri`, `softwareStatement`, `userId`, `enableEndSession`);
  - `specDigest`: SHA-256 over the canonical JSON of the policy-relevant fields,
    used for idempotent re-runs.
- Exports a redaction helper `dbErrorSummary(err)` that returns
  `{ code: err.code ?? "unknown", constraint: err.constraint ?? null }`.

### 2. `server/academy/oauth-revoke.mjs` (extraction)

`revokePair(pool, userId, clientId)` and `revokePairWithRetry(pool, userId, clientId,
retries = 1)` are moved verbatim from `revokeOnce` and its retry loop
(`server/routes/account-connections.mjs:34-60,107-120`). The route imports them. Its
behaviour, responses and tests are unchanged
(`tests/account-connections*.test.mjs`, `tests/oauth-revocation-locks.test.mjs`).
One implementation of "revoke a pair" serves both the learner and the operator, so
the lock order of the fence migration header is kept in one place.

### 3. `server/academy/oauth-client-store.mjs` (DB, injected pool)

Imported only by the script and the tests. A static test (T12) asserts that no file
under `server/` imports it.

- `preflight(pool)`: checks `to_regclass` for the seven provider tables,
  `academy_oauth_grant` and `academy_oauth_pair_fence`, and `to_regprocedure` for
  `academy_oauth_lock_pair(text,text,boolean)`, `academy_oauth_revoke_pair(text,text)`
  and `academy_oauth_fence_bump(text,text,text)`. It also checks
  `has_function_privilege(current_user, 'pg_control_system()', 'execute')`. Any
  failure refuses the command.
- `resolveResource(pool, expected)`: `oauthResource` must hold exactly one row. Its
  identifier must end in `/mcp/me` and, when `PUBLIC_BASE_URL` is set, equal
  `${PUBLIC_BASE_URL}/mcp/me` after the same normalisation as `readMcpAuthConfig`.
  The script never inserts into `oauthResource`, because the provider seeds it at boot.
- `createClient(pool, spec)`: one transaction.
  1. `SELECT ... FROM "oauthClient" WHERE "clientId" = $1 FOR UPDATE`. If the client
     exists: disabled means `refused_disabled`; same `specDigest` means `unchanged`;
     anything else means `conflict`.
  2. If no row exists but `academy_oauth_pair_fence` has rows for that id:
     `refused_reused_id`.
  3. `INSERT ... ON CONFLICT ("clientId") DO NOTHING`. Zero rows means a concurrent
     create, so re-read and classify as in step 1.
  4. Insert the `oauthClientResource` row with id `cr-<clientId>`. The CHECK
     constraints of :181-183 remain the database's own backstop.
  - `id` is `randomUUID()`. `metadata` is
    `{"academy":{"v":1,"specDigest","createdBy":actor,"createdAt","script":"<package version>"}}`
    (see Alternatives B and open question 4).
- `disableClient(pool, { clientId, actor, reason })`:
  1. Mark (transaction 1, committed):
     `UPDATE "oauthClient" SET disabled = true, "updatedAt" = now(), metadata = metadata || {disabledBy, disabledAt, disableReason} WHERE "clientId" = $1`.
     The audit fields are set only when the client is not yet disabled. Zero rows
     means `not_found`. From this commit on, authorize issues no code
     (`tests/academy-mcp-auth-provider.test.mjs:411-423`) and the bearer refuses
     every access token (`bearer.mjs:59`).
  2. Sweep: collect the pairs
     `SELECT "userId" FROM (consent ∪ academy_oauth_grant ∪ oauthAccessToken ∪ oauthRefreshToken ∪ academy_oauth_pair_fence) WHERE "clientId" = $1 AND "userId" IS NOT NULL`,
     distinct and ordered by `userId`. For each pair call `revokePairWithRetry` (its
     own transaction, so no long lock is held across learners). `fence_bump` also
     fences requests in flight for pairs with no consent row.
  3. Verify: count the client's rows in `oauthConsent`, `academy_oauth_grant`,
     `oauthAccessToken`, `oauthRefreshToken`, and authorization-code `verification`
     rows (`starts_with(value, '{"type":"authorization_code",') AND (value::jsonb -> 'query' ->> 'client_id') = $1`).
     If any count is non-zero, repeat step 2, up to 3 passes in total. The result is
     `{ status: "disabled" | "incomplete", pairs, counts }`.
  - Why the mark comes first: once it commits, no new grant can be issued that
    authenticates, so the sweep converges. Why the client is never deleted: deletion
    would make the id reusable and lose the audit (fence known case 4), and the
    `BEFORE DELETE` consent locking of the client (revocation migration) plus the
    row-lock race of known case 1 make deletion the riskier path.
  - Residual: a consent POST carrying a query signed before the mark (valid for up to
    600 s, D1) could write a consent after the sweep if the provider's consent
    endpoint does not check `disabled` (open question 5). Its tokens are refused by
    the bearer anyway. The operator re-runs `disable` after 600 s, which the script's
    receipt says explicitly (`rerun_after: <timestamp>`). T7 measures this.
- `listClients(pool)`: one query selecting only the allowed columns and aggregates
  (`count(DISTINCT "userId")` of consents, and counts of unrevoked unexpired access
  and refresh rows). It never selects `token`, `userId`, `sessionId` or
  `clientSecret`. The output schema is an explicit allow-list projection, so a
  later column is not printed by accident.

### 4. `scripts/oauth-client.mjs` (CLI)

```
node scripts/oauth-client.mjs create  --client-id <id> --name <text> --redirect-uri <uri> [--redirect-uri <uri> ...] [--uri <https>] --actor <handle> [--dry-run]
node scripts/oauth-client.mjs disable --client-id <id> --actor <handle> --reason <text>
node scripts/oauth-client.mjs list    [--json]
```

- `node:util parseArgs` with `strict: true`, so an unknown option is an error. There
  is no `--database-url`, `--secret` or `--contact`. The connection comes from
  `DATABASE_URL` only, with `ssl: dbSslConfig()` as `scripts/migrate.mjs` does. The
  script imports no part of `server/auth.mjs` or `server/app.mjs`, so it needs no
  `BETTER_AUTH_SECRET` and registers no plugin.
- Output: one JSON receipt line on stdout per write
  (`{"action","clientId","result","actor","at","script",...}`). Errors go to stderr
  as `{ "error": <fixed code>, "sqlstate", "constraint" }`. `err.message` is never
  printed, because pg messages can quote values.
- Exit codes: 0 `created`/`unchanged`/`disabled`; 1 usage or validation; 2
  `not_found`/`conflict`/`refused_*`; 3 `incomplete` sweep; 4 preflight or database
  error.
- Where it runs: inside the application container, which already has `DATABASE_URL`
  from Vault (CLAUDE.md "Deployment"). Nothing is typed on a command line that holds
  a credential, and nothing in the output is a credential, so a pasted receipt is
  safe. The exec mechanism is open question 3.
- Audit trail: the row's `metadata.academy` holds who and when for create and
  disable. The stdout receipt is pasted into the pilot issue. `createdAt`/`updatedAt`
  are standard columns. Postgres statement logging is not relied on.

### First client this serves

The recommendation is **Claude Code over a fixed-port loopback redirect** as the
first client (`client_id` such as `claude-code-local`). The host runs on the
operator's machine, there is no third-party directory or connector review, the
redirect never leaves the device, and it exercises exactly the public-client/PKCE
path the tests prove. The Claude web connector (`https://claude.ai/api/mcp/auth_callback`)
is the second candidate. It reaches a host-side callback on a third party and
therefore falls under the #634 "W6 host pilots require separate approval" gate and
the PRIVACY.md host-disclosure precondition. This proposal registers **neither**. It
only fixes the policy that would accept their URIs. Whether each host sends `resource`
and accepts a pre-registered `client_id` is open question 1.

### Tests (summary; the list is in tasks.md)

New files `tests/oauth-client-policy.test.mjs` (pure) and
`tests/oauth-client-script.test.mjs` (throwaway DB through `createThrowawayDb`, with
`initDb` and the flag on in-process, exactly like
`tests/academy-mcp-auth-provider.test.mjs:8-29`). Both are added to `test:server` in
`package.json`. The script test drives the real CLI as a child process
(`DATABASE_URL` of the throwaway DB) and then uses `makeFlow` from
`tests/helpers/mcp-oauth-flow.mjs` for the authorize/consent/token flow against the
script-created client. All users and clients are synthetic.

### Revert matrix

| Cell | Change reverted / state | Expected | Evidence |
|---|---|---|---|
| R1 | The whole PR reverted, clients exist in the DB | Rows stay. The flag-off image ignores them, and a flag-on image without the script still honours them (the provider reads rows). Disabling then requires the documented SQL (manual-removal rule plus `UPDATE disabled`). | T14 |
| R2 | Flag off with clients present | No route serves them (`mcpAuthPlugins` returns `[]`), and the script still lists and disables them. | T13 |
| R3 | `revokeOnce` extraction reverted alone | The route is unchanged in behaviour, and the existing connection tests stay green. | existing suites |
| R4 | Safety mutations: drop the `requirePKCE`, scope-from-invariants, redirect-class, mark-before-sweep or verify step | Each mutation makes a named test fail. | T15 |
| R5 | Image rolled back below the #661 fence | The script refuses (preflight), and nothing is written. | T11 |

## Alternatives

**A. Create clients through the provider's server API (`auth.api.adminCreateOAuthClient`
or `createOAuthClient` called in-process).** This is what the #637 plan's wording
"against the AS API" suggests. It was dropped as the primary path:
- it requires importing `server/auth.mjs` with `ACADEMY_MCP_AUTH=on`,
  `BETTER_AUTH_SECRET` and the full social-provider environment in the operator
  shell;
- the server API path is the same endpoint family that `clientPrivileges` and the
  blocklist exist to keep shut, so it is harder to argue it stays shut;
- the provider generates the `client_id` (no operator-chosen stable id, so no
  idempotency);
- it may accept fields (contacts, secrets) that only the DB CHECK would then refuse.

Direct SQL is the same shape the provider's own tests already accept
(`tests/helpers/mcp-oauth-flow.mjs:25-36`), and T2 proves it with a real flow. If the
reviewer prefers the API, the policy module and tests remain valid and only
`createClient` changes.

**B. An append-only audit table (`academy_oauth_client_audit`) via a migration.**
This is cleaner than `metadata`, but it needs a migration whose timestamp must follow
PR #668's `1755500000000`, which couples ordering to a PR owned elsewhere. The owner
scope also excludes migrations from this slice. It remains the fallback if T9 shows
that `metadata` is exposed by `/oauth2/public-client`.

**C. A database trigger refusing consent, code and token inserts for a disabled
client.** This would close the D1-window residual in the database, the way #656/#661
close revocation races. It was dropped for this slice (a migration, and it touches the
lock order the fence documents), and is recorded for the pilot gate if T7 shows the
provider's consent endpoint ignores `disabled`.

**D. Deleting the client instead of disabling it.** FK cascades would remove
everything at once. It was dropped because it frees the id for reuse (fence known case
4), loses the audit, and enters the known case 1 row-lock race on `oauthClient`.

## Platform impact

- **Migrations:** none. **Schema compatibility:** uses only objects from
  `1755200000000`, `1755300000000` and `1755400000000`. The preflight makes an older
  schema a refusal, not a partial write.
- **Runtime:** no change to any served route. `server/routes/account-connections.mjs`
  only changes where `revokeOnce` lives. Image size grows by three small modules.
- **Flags:** `ACADEMY_MCP` and `ACADEMY_MCP_AUTH` untouched. The script works on the
  data whatever the flag says, and creating a client with the flag off changes
  nothing a learner can reach.
- **Security:** no HTTP surface. Credentials are never on argv or in output. The
  redirect policy is an allow-list with exact match. Scopes and auth method come from
  the frozen invariants, and DB CHECKs remain the backstop.
- **Risks and mitigations:**
  - Running against a database without the fence objects (older image or restore): the preflight refuses.
  - A disable sweep deadlocks with an account or client deletion (fence known cases 1
    and 2): there is a per-pair retry, then exit 3 and a re-run.
  - D1-window consent after disable: the bearer refuses its tokens, and the operator
    re-runs `disable` after 600 s (T7 measures it).
  - Metadata exposure: T9, with fallback B.
  - Conflicts with PR #668: disjoint files (#668 does not touch `package.json`).
- **Resource impact:** none at runtime. The sweep holds one short transaction per
  learner.
