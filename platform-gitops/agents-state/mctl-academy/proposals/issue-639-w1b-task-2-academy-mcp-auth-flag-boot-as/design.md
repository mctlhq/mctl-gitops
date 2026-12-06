# Design: issue-639-w1b-task-2-academy-mcp-auth-flag-boot-as

## Current state

Repository clone at `929b216` (merge of #638, W1b task 1):

- `package.json`: `better-auth` `1.7.29` and `@better-auth/oauth-provider` `1.7.29` exact, `@modelcontextprotocol/sdk` `1.32.2`. `grep -rn "oauth-provider\|oauthProvider" server tests scripts docs` finds nothing, so the plugin is installed but never imported.
- `server/auth.mjs`: builds `auth = betterAuth({...})` at module load. `plugins` is `zitadel.config ? [genericOAuth({...})] : []`. `trustedOrigins` is `[PUBLIC_BASE_URL].filter(Boolean)` and `baseURL` is `BETTER_AUTH_URL`. `isProduction = NODE_ENV === "production"`. Boot checks are deliberately *not* thrown at module load (ES import hoisting, see the long comment above `authPool`). Instead, `readZitadelConfig(process.env)` runs at load and returns `{}`, `{ problem }` or `{ config }`, and `assertZitadelConfigValid()` throws `zitadel.problem` when app.mjs calls it. `refuseZitadelCrossLink` runs in `databaseHooks.account.create.before`.
- `server/zitadel.mjs` `readZitadelConfig(env)`: the model for the new reader. It trims values, strips trailing `/`, requires `https:` for the issuer, rejects URL credentials, and requires `BETTER_AUTH_URL` to be an http(s) URL.
- `server/app.mjs:86-106`: the boot `try` calls `initDb()`, `loadCourseCatalog()`, `assertAuthSecretConfigured()` and `assertZitadelConfigValid()`, and any throw prints `[boot] Fatal: <message>` and calls `process.exit(1)`. A second `try` calls `mountAcademyMcp(app, loadAcademyCatalog)`. `/api/auth/*` is handled by `handleAuthRequest` (line 113).
- `server/academy/mcp.mjs`: `mountAcademyMcp(app, loadCatalog, env)` mounts `/mcp` only when `env.ACADEMY_MCP === "on"`. `createMcpRouter` refuses `Authorization`/`Cookie` with 400 `credentials_not_accepted` before the Origin, rate and body guards. `/mcp/me` and well-known paths are not mounted by anything, so they fall to the SPA (GET 404 page) or the router 404.
- Tests: `tests/academy-flag-off.test.mjs` sets `ACADEMY_MCP` unset, imports `server/app.mjs`, and asserts that `/mcp` and `/.well-known/oauth-protected-resource[/mcp]` return 404. `tests/academy-mcp.test.mjs` covers the anonymous adapter. `tests/db-hard-fail.test.mjs` shows the subprocess boot pattern (`spawnSync(process.execPath, ["server/index.mjs"], { env, timeout })`, asserting a non-zero exit and a stderr match). `tests/auth.test.mjs:66` already reads `auth.options`. `test:server` in `package.json` is an explicit file list, and `node --test` runs each file in its own process, so a file may set `process.env` before importing `server/app.mjs`.
- `Dockerfile:25` sets `NODE_ENV=production`.

#637 inputs: design.md "W1b-impl" item 2 (the flag, prerequisites `ACADEMY_MCP=on`, `PUBLIC_BASE_URL`, `BETTER_AUTH_URL`, "in the same style as `assertZitadelConfigValid`"), and items 3-6 (the invariants that later tasks must configure). The original `tasks.md` at mctl-gitops `fb7ca4e04` (read through the GitHub contents API, because the local gitops checkout is shallow) lists task 2 with the DoD "when the flag is off, `plugins` is unchanged and no OAuth or well-known route exists. A misconfiguration fails the boot with a clear message", plus T1 (flag-off baseline) and T2 (anonymous separation).

Deployed state checked:

- `mctl_get_service_config(labs, mctl-academy)`: image `0.1.101`, host `academy.mctl.ai`, port 8080, base-service, `hasDatabase: true`.
- `mctl_get_service_status(labs, mctl-academy)`: Argo CD `labs-mctl-academy` Healthy / Synced, updated 2026-11-29T10:14:39Z.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`: `env` holds only `APP_ENV: production` and `MCTL_ACADEMY_STATS_ADMINS`. There is no `ACADEMY_MCP` and no `ACADEMY_MCP_AUTH`, so both flags are off in production. `PUBLIC_BASE_URL` and `BETTER_AUTH_URL` come from the ExternalSecret. Their Vault values were **not read**, so whether they are https and same-origin is not observed. It does not matter while the flag is off.
- The mctl-gitops commit `fb7ca4e04` is not in the shallow local checkout. It was read through `gh api repos/mctlhq/mctl-gitops/contents/...?ref=fb7ca4e04`.

## Proposed solution

### New module `server/academy/mcp-auth.mjs` (pure, no I/O, no better-auth import)

```js
export const MCP_AUTH_FLAG = "ACADEMY_MCP_AUTH";
export const MCP_ME_PATH = "/mcp/me";

export const MCP_AUTH_INVARIANTS = deepFreeze({
  accessTokenFormat: "opaque",
  disableJwtPlugin: true,
  allowDynamicClientRegistration: false,
  cimd: false,
  codeChallengeMethods: ["S256"],
  scopes: ["academy:progress.read"],
  resourcePath: MCP_ME_PATH,
  resourceCount: 1,
  subjectSource: "user.id",
  emailMatching: false,
  cookieAuthOnResource: false,
});

export function isMcpAuthEnabled(env) { return env.ACADEMY_MCP_AUTH === "on"; }

/** {} when off, { problem } on misconfiguration, { config } when valid. */
export function readMcpAuthConfig(env, { isProduction }) { ... }

/** The single seam. Task 2: always []. Task 4 adds oauthProvider here. */
export function mcpAuthPlugins(mcpAuth) { return []; }
```

`readMcpAuthConfig` checks, in order, and returns the first `problem`:

1. `!isMcpAuthEnabled(env)` → `{}`. Strict equality and no trim, so `On`, `true`, `1` and `" on"` are off.
2. `env.ACADEMY_MCP !== "on"` → "ACADEMY_MCP_AUTH=on requires ACADEMY_MCP=on: the personal endpoint extends the anonymous adapter and is never served without it."
3. For each of `PUBLIC_BASE_URL` and `BETTER_AUTH_URL`: trim and strip trailing `/`. The value must not be empty, must parse with `new URL`, must use `http:` or `https:`, and must have no username/password, search or hash. With `isProduction` the protocol must be `https:`.
4. `PUBLIC_BASE_URL` must be a bare origin: `new URL(base).origin === base`. Otherwise "`PUBLIC_BASE_URL` must be an origin with no path, so the resource is exactly `${PUBLIC_BASE_URL}/mcp/me`".
5. `new URL(BETTER_AUTH_URL).origin === new URL(PUBLIC_BASE_URL).origin`. Otherwise "the OAuth issuer must be Academy's own origin".
6. `resource = `${base}${MCP_ME_PATH}``. It must satisfy `new URL(resource).href === resource`, which catches default ports, upper-case hosts and IDN normalisation. Otherwise the message names both strings.
7. Return `{ config: Object.freeze({ publicBaseUrl: base, authBaseUrl, issuerOrigin, resource }) }`.

The messages follow `readZitadelConfig`: name the variable, `JSON.stringify` the bad value, and say what is required. No secret is part of any checked value.

### `server/auth.mjs` (minimal diff)

- `import { readMcpAuthConfig, mcpAuthPlugins, isMcpAuthEnabled } from "./academy/mcp-auth.mjs";`
- At load, next to `zitadel`: `const mcpAuth = readMcpAuthConfig(process.env, { isProduction });`. No throw at load, for the same hoisting reason.
- `export function assertMcpAuthConfigValid() { if (mcpAuth.problem) throw new Error(mcpAuth.problem); if (mcpAuth.config) console.warn("[mcp-auth] ACADEMY_MCP_AUTH=on: configuration validated; no OAuth provider is registered in this build."); }`
- `plugins: [...(zitadel.config ? [genericOAuth({...})] : []), ...mcpAuthPlugins(mcpAuth.config)]`. The resulting array is structurally the same as today's in every case, because the seam returns `[]`. `mcpAuthPlugins` returns `[]` when given `undefined`, so later tasks must keep that branch.

### `server/app.mjs`

Add `assertMcpAuthConfigValid` to the import and call it in the first boot `try`, directly after `assertZitadelConfigValid()`. It reuses the existing `[boot] Fatal:` and `process.exit(1)` path. No route is added. `mountAcademyMcp` is unchanged.

### What task 2 asserts now vs. later gates

Asserted in task 2 (constants plus tests):

- Single canonical resource: the derivation of `${PUBLIC_BASE_URL}/mcp/me` and its boot checks, plus `MCP_AUTH_INVARIANTS.resourcePath` and `resourceCount`.
- Own-issuer origin: the same-origin boot check.
- `codeChallengeMethods: ["S256"]`, `disableJwtPlugin: true`, DCR false, CIMD false, `subjectSource: "user.id"`, `emailMatching: false`, `cookieAuthOnResource: false`. An exact `deepStrictEqual` test pins them, together with `Object.isFrozen` on every level.
- No provider: `mcpAuthPlugins` returns `[]`. A static test asserts that no `server/**/*.mjs` imports `@better-auth/oauth-provider` or `@better-auth/cimd`.
- `/mcp` keeps refusing credentials with the flag on.
- `refuseZitadelCrossLink` stays as it is, through the existing `tests/zitadel*.test.mjs`.

Recorded as gates for tasks 3-8 (each must read its values from `MCP_AUTH_INVARIANTS` and `config.resource`, never from new literals):

- Task 4: pass `disableJwtPlugin`, `allowDynamicClientRegistration`, the S256 enforcement, the single resource and the single scope from the constants into `oauthProvider`. Replace the static "not imported" test with "imported only by `server/academy/mcp-auth.mjs`". Assert that the AS metadata `code_challenge_methods_supported` equals the constant.
- Task 7: subject taken only from the token row `userId`, with a test that it equals `subjectSource`. Next-use revocation through the DB lookup.
- Task 8: PRM `resource` equals `config.resource`, and `authorization_servers` has exactly one entry on `issuerOrigin`. The well-known routes are mounted only inside `if (mcpAuth.config)`.
- Task 3: `ON DELETE CASCADE` (not expressible as a task 2 constant).

## Alternatives

- **Put the flag check inline in `server/auth.mjs` and `server/app.mjs`** (no new module). Dropped: the validation could not be unit-tested without re-importing `auth.mjs` per env, which builds a `pg.Pool` and `betterAuth` each time. A pure reader mirrors the tested `readZitadelConfig` pattern.
- **Mount stub `/mcp/me` and PRM routes that return 404 or 501 when the flag is on.** Dropped: that would be a route-table change with the flag on, and the issue requires that flag-on-valid expose nothing. A stub also invites later tasks to fill it in without the seam.
- **Add an `ACADEMY_MCP_RESOURCE` variable and assert that it equals `${PUBLIC_BASE_URL}/mcp/me`.** Dropped: a second source of truth for the resource, with no value beyond a typo trap. It is recorded as an open question.
- **Throw at module load when the flag is misconfigured.** Dropped for the hoisting reason documented in `server/auth.mjs`: the throw would bypass the `[boot] Fatal:` path.

## Platform impact

- **Migrations:** none. **Dependencies:** none (task 1 already installed 1.7.29).
- **Backward compatibility:** the flag is unset in `services/labs/mctl-academy/values.yaml`, so production behaviour is unchanged. A fingerprint test against a fixture captured on base `929b216`, plus route-table equality, proves it in CI. The flag is a colon-free scalar, so it would be safe in `env:` (CLAUDE.md), but this proposal does not set it anywhere.
- **Resources:** one pure function at boot. No runtime cost per request.
- **Risks and mitigations:**
  - The fingerprint fixture can go stale when an unrelated PR changes `betterAuth` options. Mitigation: the fixture lives in `tests/fixtures/` and is regenerated by one script command, so the diff shows up in review.
  - Someone sets the flag to `on` in labs by mistake. The pod then refuses to boot unless `ACADEMY_MCP=on` and the URLs are correct. If they are correct, it boots with nothing exposed and logs one warning line. Either way nothing is issued.
  - The same-origin rule could reject a legitimate split-origin deployment. None exists, and the gitops ingress serves both hosts from one service.
- **Deployment:** none. Release-please may cut a patch tag on merge. Deploying it is a normal flag-off release.
