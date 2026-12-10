# MCP adapter W1a: P3 follow-ups from #635 review

## Context
Issue #636 collects six P3 findings from the review of #635 (W1a of #634, the opt-in
anonymous read-only MCP adapter behind `ACADEMY_MCP=on`). None blocks, because
`ACADEMY_MCP` is off in every deployed environment, but together they leave a
Host-trusting CSRF fallback in `server/middleware/csrf.mjs`, a misleading comment in
`server/academy/mcp.mjs`, a missing duplicate-domain check in
`server/academy/catalog.mjs`, no app-level flag-on test, `shared/` outside the
`.mjs` typecheck, and no CI job that builds and boots the Docker image (the T-A5
evidence so far was manual).

The issue asks for all six fixes in one compact PR, each behavioural fix guarded by
a test that fails when the fix is reverted, and a new CI image job shown red once on
a deliberate mutation.

## User stories
- AS a maintainer I WANT the CSRF check to never derive the expected origin from the
  attacker-controllable `Host` header SO THAT a missing `PUBLIC_BASE_URL` cannot widen
  the accepted origin set.
- AS a maintainer I WANT the catalogue loader to fail closed on a duplicate
  `mock.domains` id SO THAT the MCP adapter never reports a catalogue where one domain
  is double-counted and another is missing.
- AS a reviewer I WANT an app-level test with `ACADEMY_MCP=on` SO THAT middleware order
  (`securityHeaders`, SPA fallback) around `/mcp` is proven on the real `server/app.mjs`.
- AS a maintainer I WANT `shared/**/*.mjs` type-checked against `shared/progress.d.mts`
  SO THAT the declaration file cannot silently drift from the implementation.
- AS a release owner I WANT CI to build and boot the production image SO THAT the
  flag-off and flag-on route surfaces are verified on the artefact that actually ships.

## Acceptance criteria (EARS)
- IF `PUBLIC_BASE_URL` is unset AND a state-changing request carries an `Origin` whose
  host is not a loopback host THEN THE SYSTEM SHALL answer 403, regardless of the
  `Host` header value (including when `Origin` equals `http://<Host>`).
- IF `PUBLIC_BASE_URL` is unset AND the request `Origin` is an `http:`/`https:` loopback
  origin (`localhost`, `127.0.0.1`, `[::1]`) THEN THE SYSTEM SHALL accept it.
- WHEN `PUBLIC_BASE_URL` is set with a trailing slash, a path, or upper-case scheme/host
  THE SYSTEM SHALL accept an `Origin` equal to its normalised `URL.origin`.
- IF `PUBLIC_BASE_URL` is set but not a parseable URL THEN THE SYSTEM SHALL reject every
  request that carries an `Origin`.
- WHILE a request carries `Sec-Fetch-Site: cross-site` THE SYSTEM SHALL answer 403
  (unchanged).
- WHEN a request carries neither `Origin` nor `Sec-Fetch-Site` THE SYSTEM SHALL let it
  through (unchanged; scripted clients stay supported).
- IF a course in the generated catalogue lists the same `mock.domains` id twice THEN
  `loadAcademyCatalog` SHALL throw, naming the course and the duplicated id.
- WHEN `server/app.mjs` is loaded with `ACADEMY_MCP=on` and a generated fixture
  THE SYSTEM SHALL answer `POST /mcp` with the `securityHeaders` baseline headers, and
  `GET /mcp` SHALL NOT return the SPA `index.html` document.
- WHEN `bun run typecheck` runs THE SYSTEM SHALL type-check `shared/**/*.mjs`, and
  `shared/progress.d.mts` SHALL agree with `shared/progress.mjs`.
- WHEN CI runs on a pull request THE SYSTEM SHALL build the repo `Dockerfile` without
  pushing, boot it against a throwaway Postgres 16 with SSL and a pre-created
  `academy_readonly` role using synthetic secrets only, and assert flag-off statuses:
  `/healthz`, `/readyz`, `/` are 200; `/mcp`, `/mcp/me`, `/.well-known/oauth-*` and
  `/api/auth/oauth2/*` are 404.
- WHEN the same image boots with `ACADEMY_MCP=on` THE SYSTEM SHALL answer `tools/list`
  with exactly `academy_catalog` and `academy_course`.
- WHEN the image job completes THE SYSTEM SHALL record the image size in the job summary.
- WHILE `ACADEMY_MCP` is unset THE SYSTEM SHALL keep every flag-off route status as today.

## Out of scope
- better-auth configuration, OAuth, `ACADEMY_MCP_AUTH`, `/mcp/me` implementation,
  migrations, dependency changes, content and GitOps (W1b: #637, #639).
- Enabling `ACADEMY_MCP` in any environment.
- Making the server import `shared/progress.mjs`; only comments that describe it as
  current are corrected, and the `COPY shared ./shared` in the `Dockerfile` stays.
- Pushing the CI-built image anywhere.

## Open questions
- The optional hardening in item 2 (check `Host` against the loopback set when no base
  URL is configured) is proposed as included for `/mcp` only; if the reviewer prefers
  the strictly minimal PR it can be dropped without affecting any other criterion.
- The deliberate red run of the image job must be produced by the implementer on a
  throwaway commit (e.g. an `/mcp` 200 mutation) and reverted; the proposal cannot
  produce that link itself.
- Whether `/api/auth/oauth2/*` is fully 404 today was not executed here; the existing
  `tests/academy-flag-off.test.mjs` is the reference. If any of those paths answers
  non-404 on `main`, the job asserts the observed baseline and the discrepancy is
  reported on the PR rather than changed (flag-off statuses must not change).
