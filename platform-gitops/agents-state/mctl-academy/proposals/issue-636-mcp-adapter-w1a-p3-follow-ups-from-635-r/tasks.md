# Tasks: issue-636-mcp-adapter-w1a-p3-follow-ups-from-635-r

- [ ] 1. Create `server/middleware/origin.mjs` exporting `originAllowed` and
  `LOOPBACK_HOSTS` moved verbatim from `server/academy/mcp.mjs`; import (and re-export)
  them in `mcp.mjs`. — DoD: `tests/academy-mcp.test.mjs` passes unchanged.
- [ ] 2. Rewrite `requireSameOrigin` in `server/middleware/csrf.mjs` to use
  `originAllowed(origin, process.env.PUBLIC_BASE_URL)`, drop the `c.req.url` fallback,
  keep the `Sec-Fetch-Site: cross-site` rejection and the no-header pass-through; update
  the doc comment. (depends on 1) — DoD: no reference to `c.req.url` in csrf.mjs; all
  existing attempts/votes/account/reports tests pass.
- [ ] 3. In `createMcpRouter` (`server/academy/mcp.mjs`), correct the comment above the
  Origin check (browsers send Origin on every non-GET/HEAD request, same-origin
  included) and, when no base URL is configured, also reject a `Host` whose hostname is
  not in `LOOPBACK_HOSTS` with 403 `origin_not_allowed`. (depends on 1) — DoD: comment
  accurate; new test covers the Host case.
- [ ] 4. In `loadAcademyCatalog` (`server/academy/catalog.mjs`), track domain ids per
  course in a `Set` and fail `${course}: duplicate domain ${id}` on repeat. — DoD: load
  throws on a fixture with a duplicated domain.
- [ ] 5. Add `tests/academy-flag-on.test.mjs` loading `server/app.mjs` with
  `ACADEMY_MCP=on` and `ACADEMY_MCP_GENERATED_DIR` from `writeGeneratedFixture()`;
  register it in `package.json` `test:server`. (depends on 3) — DoD: test passes and
  fails if `mountAcademyMcp` is moved after the SPA handler or before `securityHeaders`.
- [ ] 6. Add `"shared/**/*.mjs"` to `tsconfig.check.json` `include`, correct its header
  comment, add a type-level conformance check binding `shared/progress.mjs` to
  `shared/progress.d.mts`, fix any errors exposed. — DoD: `bun run typecheck` green; a
  deliberate signature change in either file makes it red.
- [ ] 7. Correct the comments that describe server use of `shared/progress.mjs` as
  current (`shared/progress.mjs` header, `client/src/services/progressStore.ts` ~L643,
  `Dockerfile` comment above `COPY shared ./shared`); keep the `COPY`. — DoD: no comment
  claims the server imports it today.
- [ ] 8. Add `scripts/ci-image-smoke.sh` and an `image` job in
  `.github/workflows/ci.yml`: Postgres 16 with SSL (self-signed cert via openssl,
  `docker run`), `CREATE ROLE academy_readonly LOGIN`, `docker build` with the
  `github_token` build secret and no push, flag-off boot asserting 200 for `/healthz`,
  `/readyz`, `/` and 404 for `/mcp` (GET, POST), `/mcp/me`, `/.well-known/oauth-*`,
  `/api/auth/oauth2/*`; flag-on boot asserting `tools/list` names are exactly
  `academy_catalog`, `academy_course`; image size to `$GITHUB_STEP_SUMMARY`; container
  logs on failure. — DoD: job green on the PR.
- [ ] 9. Produce the red run: push a throwaway commit making flag-off `/mcp` return 200,
  record the failing `image` run URL, revert. (depends on 8) — DoD: PR body links it.
- [ ] 10. Open the PR with `Refs #636` and `Refs #634` (not `Closes`), merge commit, no
  squash. — DoD: all suites green; close #636 by hand after merge.

## Tests
- [ ] T1. CSRF, no `PUBLIC_BASE_URL`: request to `/api/attempts` with
  `Host: evil.example` and `Origin: http://evil.example` gets 403 (fails if the
  `c.req.url` fallback is restored).
- [ ] T2. CSRF, no `PUBLIC_BASE_URL`: `Origin: http://localhost:5173` is accepted.
- [ ] T3. CSRF, `PUBLIC_BASE_URL=https://Academy.Example/`: `Origin:
  https://academy.example` is accepted; `Origin: https://other.example` gets 403
  (fails if normalisation is removed).
- [ ] T4. CSRF: `Sec-Fetch-Site: cross-site` still 403; no Origin and no Fetch Metadata
  still passes.
- [ ] T5. MCP: with no base URL, `Host: evil.example` plus loopback Origin gets 403
  `origin_not_allowed`; loopback Host passes.
- [ ] T6. Catalogue: `writeGeneratedFixture({ mutate })` duplicating a `mock.domains` id
  (with counts adjusted so the sum still matches) makes `loadAcademyCatalog` throw with
  `duplicate domain`.
- [ ] T7. App level, flag on: `POST /mcp` `tools/list` returns the two tools and the
  security headers; `GET /mcp` is not the SPA document.
- [ ] T8. `bun run typecheck` covers `shared/progress.mjs` and the conformance check.
- [ ] T9. CI `image` job green; red run on the deliberate mutation linked in the PR.
- [ ] T10. Full `test:server`, `test:content`, `lint`, `format:check`, `typecheck`,
  client build and e2e pass; `tests/academy-flag-off.test.mjs` unchanged and green.

## Rollback
Revert the merge commit. There is no migration, no dependency or GitOps change, and
`ACADEMY_MCP` stays off, so a revert plus the normal tag/deploy restores the previous
behaviour. If only the CSRF change misbehaves in production (e.g. an unexpected
`PUBLIC_BASE_URL` value), revert task 2 alone; the CI job and tests are independent and
can stay.
