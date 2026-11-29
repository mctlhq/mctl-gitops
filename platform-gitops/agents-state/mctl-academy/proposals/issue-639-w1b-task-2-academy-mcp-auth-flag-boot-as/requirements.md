# W1b task 2: ACADEMY_MCP_AUTH flag, boot assertions and the inert OAuth seam

## Context

Issue mctlhq/mctl-academy#639 (epic #634, follows #637) asks for a proposal for
exactly one task of the W1b-impl slice from the #637 proposal: task 2, "Add the
`ACADEMY_MCP_AUTH` flag and its boot assertions". Task 1 (#638) is merged:
`package.json` pins `better-auth` and `@better-auth/oauth-provider` at `1.7.29`
and nothing imports or registers the provider plugin. The binding design is the
#637 proposal (AS verdicts: A CONDITIONAL GO, B1 and B2 NO-GO) and its original
13-task list at mctl-gitops `fb7ca4e04`.

Task 2 adds a second flag, a pure configuration reader that decides whether the
OAuth provider *may* later be enabled, fail-closed boot assertions in the style
of `assertZitadelConfigValid`, frozen forward-invariant constants, and one code
seam (`mcpAuthPlugins`) that later tasks will plug `oauthProvider` into. In task
2 that seam always returns an empty list. Even with `ACADEMY_MCP_AUTH=on` and a
valid configuration the system registers no OAuth plugin, mounts no `/mcp/me`,
no Protected Resource Metadata (PRM) and no AS metadata route, and issues
nothing. This matters because it lets tasks 3-13 land behind a flag whose
validation and invariants are already fixed and tested, so a later task cannot
weaken them silently.

## User stories

- AS the Academy owner I WANT a flag whose misconfiguration stops the pod at boot SO THAT OAuth can never come up half-configured, on the wrong origin, or without the anonymous adapter it extends.
- AS an operator I WANT `ACADEMY_MCP_AUTH` unset or off to leave every route and the `betterAuth` options exactly as on `main` SO THAT merging task 2 is a no-op in every deployed environment.
- AS an anonymous MCP client I WANT `/mcp` to keep refusing `Authorization` and `Cookie` in both flag states SO THAT the W1a contract never depends on the new flag.
- AS a reviewer of tasks 3-8 I WANT the RFC 8707 resource, PKCE S256, opaque-token, no-DCR/no-CIMD and subject-mapping invariants encoded as frozen constants with tests SO THAT relaxing one is a visible diff that fails CI.

## Acceptance criteria (EARS)

Flag semantics:

- WHILE `ACADEMY_MCP_AUTH` is not exactly the string `on` (unset, empty, `On`, `ON`, `true`, `1`, ` on`, `on ` or any other value) THE SYSTEM SHALL treat the flag as off, perform no new validation, and print no new log line.
- WHILE the flag is off THE SYSTEM SHALL produce `betterAuth` options whose deterministic fingerprint equals the fingerprint recorded on `main` at the PR's base commit, and SHALL expose the same Hono route table (`app.routes`) and the same HTTP status for `/mcp`, `/mcp/me`, `/.well-known/oauth-protected-resource`, `/.well-known/oauth-protected-resource/mcp`, `/.well-known/oauth-protected-resource/mcp/me`, `/.well-known/oauth-authorization-server`, `/.well-known/oauth-authorization-server/api/auth`, `/.well-known/openid-configuration`, `/api/auth/oauth2/authorize`, `/api/auth/oauth2/token`, `/api/auth/oauth2/register` and `/api/auth/.well-known/oauth-authorization-server` as `main`, with `ACADEMY_MCP` both unset and `on`.

Boot assertions (flag exactly `on`):

- IF `ACADEMY_MCP_AUTH=on` and `ACADEMY_MCP` is not exactly `on` THEN THE SYSTEM SHALL refuse to boot with `[boot] Fatal:` and a message naming both variables.
- IF `ACADEMY_MCP_AUTH=on` and `PUBLIC_BASE_URL` or `BETTER_AUTH_URL` is unset or empty THEN THE SYSTEM SHALL refuse to boot with a message naming the missing variable.
- IF `ACADEMY_MCP_AUTH=on` and `PUBLIC_BASE_URL` or `BETTER_AUTH_URL` is not a parseable `http:`/`https:` URL, carries credentials, a query or a fragment THEN THE SYSTEM SHALL refuse to boot.
- IF `ACADEMY_MCP_AUTH=on` and `NODE_ENV=production` and either URL is not `https:` THEN THE SYSTEM SHALL refuse to boot.
- IF `ACADEMY_MCP_AUTH=on` and `PUBLIC_BASE_URL` (after removing trailing `/`) is not a bare origin, so that the canonical resource URI would not be exactly `${PUBLIC_BASE_URL}/mcp/me`, THEN THE SYSTEM SHALL refuse to boot.
- IF `ACADEMY_MCP_AUTH=on` and the origin of `BETTER_AUTH_URL` differs from the origin of `PUBLIC_BASE_URL` THEN THE SYSTEM SHALL refuse to boot, because discovery may only ever describe Academy's own issuer.
- IF the canonical resource URI computed by the reader does not equal, as a string, `${PUBLIC_BASE_URL}/mcp/me` after URL round-tripping THEN THE SYSTEM SHALL refuse to boot (defence against URL normalisation differences such as default ports or case).
- WHEN every assertion passes THE SYSTEM SHALL boot and SHALL log exactly one line stating that the OAuth seam is validated and that no provider is registered.

Inert seam (task 2 only):

- WHILE `ACADEMY_MCP_AUTH=on` with a valid configuration THE SYSTEM SHALL return an empty list from `mcpAuthPlugins`, register no OAuth provider plugin, mount no `/mcp/me`, PRM or AS metadata route, add no `/api/auth/oauth2/*` endpoint, and issue no code, token or client; its `betterAuth` fingerprint and route table SHALL equal the flag-off ones.
- THE SYSTEM SHALL NOT import `@better-auth/oauth-provider` or `@better-auth/cimd` from any file under `server/` in task 2.

Anonymous adapter:

- WHILE `/mcp` is mounted, in both `ACADEMY_MCP_AUTH` states, THE SYSTEM SHALL refuse any `Authorization` or `Cookie` header with 400 `credentials_not_accepted` and SHALL list only `academy_catalog` and `academy_course`.

Forward invariants:

- THE SYSTEM SHALL export a deep-frozen `MCP_AUTH_INVARIANTS` constant whose exact contents are asserted by a test: opaque access tokens (`disableJwtPlugin: true`), `allowDynamicClientRegistration: false`, `cimd: false`, `codeChallengeMethods: ["S256"]`, `scopes: ["academy:progress.read"]`, `resourcePath: "/mcp/me"`, `resourceCount: 1`, `subjectSource: "user.id"`, `emailMatching: false`, `cookieAuthOnResource: false`.
- THE SYSTEM SHALL keep `refuseZitadelCrossLink` and its existing tests unchanged.

Tests:

- WHEN any guarded line added by task 2 is reverted THE SYSTEM's `test:server` run SHALL fail in at least one named test, and every new test file SHALL be listed in the explicit `test:server` script.

## Out of scope

- Tasks 3-13 of the original W1b-impl list: OAuth tables migration, `oauthProvider` configuration, operator client script, consent page, bearer verifier, `/mcp/me` transport and PRM, `getUserAttemptLog` and the tie-break, `academy_get_progress`, connected apps, docs and PRIVACY.md, and their test wiring. They appear only in the deferred table in tasks.md.
- Any dependency change, migration, client registration, token issuance, enabling `ACADEMY_MCP` or `ACADEMY_MCP_AUTH` in any deployed environment, GitOps service change or deploy.
- Any new environment variable other than `ACADEMY_MCP_AUTH` (in particular no resource-URI override variable).
- Changes to `/mcp` behaviour, `server/zitadel.mjs`, sign-in flows, sessions or the CSP/security headers.

## Open questions

- "Production" for the https assertion is read as `NODE_ENV === "production"`, the same predicate `server/auth.mjs` and `server/db.mjs` use (the Dockerfile sets it). `APP_ENV: production` in the gitops `values.yaml` is not consulted. Should `APP_ENV` also count?
- The issue describes a "canonical resource URI that is not exactly `${PUBLIC_BASE_URL}/mcp/me`" as a boot failure, but no variable carries a resource URI today. This proposal derives the URI from `PUBLIC_BASE_URL` only and fails boot when `PUBLIC_BASE_URL` is not a bare origin or the derived URI does not round-trip unchanged. No override variable is added. If the owner wants an explicit `ACADEMY_MCP_RESOURCE` that must equal the derived value, that is a small follow-up.
- The same-origin requirement for `BETTER_AUTH_URL` and `PUBLIC_BASE_URL` goes slightly beyond the issue text. It is how this proposal encodes "discovery served only for Academy's own issuer". Production sets both through Vault and the values were not read, so it is not known whether they are equal today. This does not matter while the flag is off.
- The exact issuer string (`BETTER_AUTH_URL` vs `${BETTER_AUTH_URL}/api/auth`) and the RFC 8414 metadata path are left to task 4/8, as the #637 design says. Task 2 checks only the origin.
