# Design: issue-636-mcp-adapter-w1a-p3-follow-ups-from-635-r

## Current state

- `server/middleware/csrf.mjs` `requireSameOrigin` computes
  `process.env.PUBLIC_BASE_URL || new URL(c.req.url).origin` and compares it to the
  raw `Origin` string. Two defects: the fallback is derived from `Host` (attacker
  controlled under DNS rebinding), and a configured value is not normalised, so
  `https://academy.mctl.ai/` or a case variant never equals a browser `Origin`.
  It guards `POST /api/reports` (`server/app.mjs:196`), `POST/DELETE /api/attempts`
  (`server/routes/attempts.mjs`), `PUT/DELETE /api/votes/:questionId`
  (`server/routes/votes.mjs`) and `DELETE /api/account` (`server/routes/account.mjs`).
- `server/academy/mcp.mjs` already has the correct primitive, `originAllowed(origin,
  configured)`: parses `Origin`, requires it to be a canonical origin, compares with
  `new URL(configured).origin`, and without a configured value accepts only
  `LOOPBACK_HOSTS = {localhost, 127.0.0.1, [::1]}`. The comment above its call site in
  `createMcpRouter` says "a browser always sends Origin on a cross-origin POST", which
  is the wrong reason: after DNS rebinding the request is same-origin to the browser;
  what protects the endpoint is that browsers send `Origin` on every non-GET/HEAD
  request, same-origin included.
- `server/academy/catalog.mjs` `loadAcademyCatalog` (around L111) maps
  `mock.domains` to frozen entries and checks only that the sum of per-domain counts
  equals `publishedQuestionCount`. A duplicated id is counted twice, so the sum can
  still match while another domain is absent. Course ids are already de-duplicated
  (`duplicate course`), domain ids are not.
- `server/academy/mcp.mjs` `mountAcademyMcp(app, loadCatalog, env)` returns early unless
  `env.ACADEMY_MCP === "on"`, then `app.route("/mcp", createMcpRouter(...))`.
  `server/app.mjs` mounts it after `app.use("*", securityHeaders)` (L39) and before the
  static/SPA fallback (`app.get("/*", createSpaHandler(...))`, L326). The catalogue
  directory is overridable with `ACADEMY_MCP_GENERATED_DIR`.
- Tests: `tests/academy-mcp.test.mjs` exercises the router on a standalone Hono;
  `tests/academy-flag-off.test.mjs` imports `server/app.mjs` with the flag unset;
  `tests/helpers/academy-generated-fixture.mjs` exports `writeGeneratedFixture({ bundle,
  catalog, mutate })`. No test imports `server/app.mjs` with `ACADEMY_MCP=on`. Because
  `server/app.mjs` is a module singleton, the flag-on test must be its own test file
  (its own `node --test` process) to avoid sharing the flag-off instance.
- `tsconfig.check.json` `include` is `server/`, `migrations/`, `scripts/`, `tests/`
  only; its header comment claims "Coverage is now the whole .mjs side", which is false
  for `shared/`. `shared/progress.mjs` + `shared/progress.d.mts` are consumed by
  `client/src/services/progressStore.ts` only; nothing under `server/` imports them.
  `shared/progress.mjs` header ("shared by the Vue client ... and the server") and
  `client/src/services/progressStore.ts` ~L643 ("so the server computes identical
  numbers") describe a future state.
- `Dockerfile`: two-stage `oven/bun:1-alpine` build; runner copies `server`, `shared`,
  `content`, `migrations`, `client/dist`, `client/src/seo`,
  `client/src/course-catalog.json`, `server/generated`; `CMD bun run server/index.mjs`;
  `NODE_ENV=production`, so `server/db-ssl.mjs` requests SSL
  (`rejectUnauthorized: false`). `initDb()` in `server/db.mjs` runs migrations at boot,
  and migration `1755100000000_academy_readonly_role` needs the `academy_readonly` role
  to pre-exist.
- `.github/workflows/ci.yml` has jobs `lint`, `content`, `client`, `migrations`; none
  builds or runs the image. The client install in the Dockerfile needs a GitHub
  Packages token via `--mount=type=secret,id=github_token` (empty is tolerated for a
  public package only if the registry allows it; the `client` job uses
  `secrets.GITHUB_TOKEN` for the same reason).

Deployed state checked:
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`: image tag `0.1.101`,
  `env` has only `APP_ENV` and `MCTL_ACADEMY_STATS_ADMINS`; no `ACADEMY_MCP` key, so the
  flag is off in production. `PUBLIC_BASE_URL` arrives via the external secret
  `mctl-academy-secrets` (Vault `teams/labs/mctl-academy`), so production always takes
  the configured-origin branch of the CSRF check. Its exact value (trailing slash or
  not) is in Vault and was not observed.
- No mctl MCP read call was needed beyond the gitops file; service status was not
  queried because nothing here changes deployment.

## Proposed solution

1. **Shared origin predicate.** Move `originAllowed` and `LOOPBACK_HOSTS` from
   `server/academy/mcp.mjs` to a new `server/middleware/origin.mjs` (exported
   unchanged); `mcp.mjs` re-imports it (and may re-export it so existing tests keep
   their import path). `requireSameOrigin` becomes:
   ```js
   const origin = c.req.header("origin");
   const fetchSite = c.req.header("sec-fetch-site");
   if (fetchSite === "cross-site" || (origin !== undefined && !originAllowed(origin, process.env.PUBLIC_BASE_URL))) {
     return c.json({ error: "Cross-origin request rejected." }, 403);
   }
   return next();
   ```
   No reference to `c.req.url`. Local dev and `app.request()` tests continue to work
   because their origin is `http://localhost`. The doc comment states the explicit
   fallback (loopback only) and why `Host` is not used.
2. **MCP comment + optional Host hardening.** Rewrite the comment above the Origin
   check in `createMcpRouter`: browsers send `Origin` on every non-GET/HEAD request
   including same-origin ones, so a rebound page cannot omit it; absence therefore means
   a non-browser client. Hardening: when no base URL is configured, also require the
   `Host` header's hostname (port stripped) to be in `LOOPBACK_HOSTS`; otherwise 403
   `origin_not_allowed`. This applies to `/mcp` only (flag-on, never deployed), so no
   flag-off behaviour changes.
3. **Duplicate domain ids.** In `loadAcademyCatalog`, keep a `Set` per course inside
   the `mock.domains.map` and `fail(\`${c.id}: duplicate domain ${d.id}\`)` on repeat,
   before counts are summed.
4. **App-level flag-on test.** New `tests/academy-flag-on.test.mjs`: imports
   `./helpers/client-dist-fixture.mjs`, calls `writeGeneratedFixture()`, sets
   `ACADEMY_MCP=on` and `ACADEMY_MCP_GENERATED_DIR` before dynamically importing
   `../server/app.mjs`. Asserts: `POST /mcp` `tools/list` succeeds and carries the
   `securityHeaders` headers (same names asserted in `tests/security-headers.test.mjs`,
   e.g. `content-security-policy`, `x-content-type-options`); `GET /mcp` and
   `GET /mcp/anything` answer 405 from the router and their body is not the SPA
   `index.html` (no `<!doctype html>`, no fixture marker from `client-dist-fixture`).
   Added to `test:server` in `package.json`.
5. **Typecheck `shared/`.** Add `"shared/**/*.mjs"` to `tsconfig.check.json` `include`
   and fix the header comment. Add a type-level conformance check so the `.d.mts` and
   the `.mjs` cannot drift: a small `shared/progress.check.mjs` (or a block in an
   existing test under `tests/`) that does
   `/** @type {typeof import("./progress.d.mts")} */ const _ = await import("./progress.mjs")`
   style assignment, so tsc fails on any signature mismatch. Fix whatever errors the
   new include surfaces in `shared/progress.mjs` / `shared/progress.d.mts` without
   changing runtime behaviour. Reword the `shared/progress.mjs` header and the
   `progressStore.ts` comment to say the server is a planned consumer (W1b task 9).
   The `Dockerfile` `COPY shared ./shared` stays; its comment says "planned server use".
6. **CI image job.** New job `image` in `.github/workflows/ci.yml`:
   - `services.postgres: postgres:16-alpine`, with SSL enabled by a command override
     (`-c ssl=on -c ssl_cert_file=/etc/ssl/certs/ssl-cert-snakeoil.pem ...`) or, since
     alpine has no snakeoil cert, by starting Postgres via `docker run` in a step that
     first generates a self-signed cert with `openssl` and mounts it. The step approach
     is preferred because GitHub service containers cannot run a pre-start script.
   - Create `academy_readonly LOGIN` with `psql`, exactly as the `client` job does.
   - `docker build` with `--secret id=github_token,env=GITHUB_TOKEN` (ambient
     `secrets.GITHUB_TOKEN`), tag `mctl-academy:ci`, no push. Prefer plain
     `docker build` over a new third-party action (no dependency change).
   - Boot A (flag off): `docker run -d --network host` with synthetic
     `DATABASE_URL=postgresql://postgres:postgres@localhost:5432/ci?sslmode=require`,
     `BETTER_AUTH_SECRET`, `BETTER_AUTH_URL`/`PUBLIC_BASE_URL=http://localhost:8080`,
     dummy `GITHUB_CLIENT_ID/SECRET`. Poll `/healthz`, then assert with
     `curl -s -o /dev/null -w '%{http_code}'`: 200 for `/healthz`, `/readyz`, `/`;
     404 for `GET`/`POST /mcp`, `/mcp/me`, `/.well-known/oauth-protected-resource`,
     `/.well-known/oauth-protected-resource/mcp`, `/.well-known/oauth-authorization-server`,
     `/api/auth/oauth2/authorize`, `/api/auth/oauth2/token`. Dump `docker logs` on failure.
   - Boot B (flag on, second container, different port): same env plus `ACADEMY_MCP=on`;
     POST `tools/list` JSON-RPC with `accept: application/json, text/event-stream`;
     parse with `jq` and assert the sorted tool names equal
     `["academy_catalog","academy_course"]`.
   - Write `docker image inspect -f '{{.Size}}'` (human-readable) to
     `$GITHUB_STEP_SUMMARY`.
   - The assertions live in a checked-in script `scripts/ci-image-smoke.sh` so the job
     YAML stays short and the script can be run locally.
   The red-once evidence is a throwaway commit on the PR branch that makes flag-off
   `/mcp` answer 200, pushed, observed red, then reverted; its run URL goes in the PR
   body.

## Alternatives

- **Keep `new URL(c.req.url).origin` but validate Host against an allowlist.** Rejected:
  duplicates `originAllowed`'s logic with a second allowlist and still lets the request
  shape choose the reference.
- **Require `PUBLIC_BASE_URL` at boot and fail closed without it.** Rejected for now:
  breaks local dev and every `app.request()` test that relies on unset config; the
  loopback fallback gives the same safety without a boot-time change.
- **Testcontainers or docker-compose for the image smoke.** Rejected: adds a
  dependency (out of scope) or a second config file; a shell script with `docker run`
  is enough and has no new dependency.
- **Flag-on test inside `academy-flag-off.test.mjs` via a second import.** Rejected:
  ES module caching gives back the same flag-off app instance.

## Platform impact

- No migration, no dependency change, no GitOps change, no deploy needed for the
  behaviour to take effect beyond the normal release.
- CSRF: production sets `PUBLIC_BASE_URL`, so the only production-visible change is
  normalisation, which can only accept more correct same-origin requests (a value with
  a trailing slash previously rejected every browser `Origin`). Risk: if the Vault
  value were a non-URL, all browser mutations would 403. Mitigation: today's raw string
  compare would already reject them unless the string was exactly an origin, in which
  case `new URL(x).origin === x` and behaviour is identical.
- Local dev without `PUBLIC_BASE_URL` on a non-loopback host (e.g. a LAN IP) would now
  403 browser mutations; set `PUBLIC_BASE_URL`. Documented in the comment.
- CI: one more job, roughly the cost of a Docker build (minutes); runs in parallel with
  others. Uses only synthetic secrets plus the ambient `GITHUB_TOKEN` for the package
  install; on fork PRs that token is read-only and still works, as in the `client` job.
- `ACADEMY_MCP` remains off everywhere; flag-off route statuses are unchanged and now
  asserted on the real image.

## Open questions

- `PUBLIC_BASE_URL`'s exact Vault value was not observed; normalisation makes the fix
  safe either way.
- Whether the Docker client install succeeds with the ambient `GITHUB_TOKEN` as a build
  secret is inferred from the `client` job, not executed here.
- The optional `/mcp` Host hardening is included; drop it if the reviewer wants the
  minimum.
