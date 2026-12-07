# Tasks: issue-231-q26-public-read-only-mcp-endpoint-at-dmi

- [ ] 1. **Journal entry.** Create `src/content/journal/2026-12-07-q26-public-read-only-mcp.md` with `status: in_progress`, following `docs/journal.md`: `issue: https://github.com/mctlhq/portfolio/issues/231`, `proposal_slug: issue-231-q26-public-read-only-mcp-endpoint-at-dmi`, `visibility: public`, EN and RU `title` and `decided`, `interventions: []`. Name no token, account id or non-public hostname. — DoD: `test/journal*.test.ts` pass and it is the only `in_progress` entry.

- [ ] 2. **Dependencies.** Add `@modelcontextprotocol/sdk` to `dependencies`, pinned to the version whose `SUPPORTED_PROTOCOL_VERSIONS` contains `2025-11-25`, `2025-06-18` and `2025-03-26`, and which ships `WebStandardStreamableHTTPServerTransport`. Add `yaml` and `ajv` to `devDependencies`. Regenerate `package-lock.json` with `npm install --package-lock-only` only, and check that every platform binding the tree declares is recorded. Do not add `wrangler`. — DoD: `npm ci` succeeds from the lockfile, and `git diff package-lock.json` shows no pruned platform bindings.

- [ ] 3. **Catalog generator** (depends on 2). Write `scripts/build-mcp-catalog.mjs`:
  - exports `buildCatalog({ projectsDir, metrics, ui, chipRu, version })` and `serializeCatalog(obj)`;
  - run as a script, writes identical bytes to `public/mcp-catalog.json` and writes `worker/generated/catalog.mjs` (`export const CATALOG_JSON`, `export const CONTENT_DIGEST`).

  Follow design.md "Catalog generation":
  - explicit field whitelist; `/work/` order (platform then product, by `order`);
  - RU side as `ProjectCard.astro` renders it (EN `name`, `chipRu` stack, RU summary, highlights and link labels);
  - highlights from `- ` body lines; any other non-blank body line throws;
  - metrics `repos`, `commits`, `releases` (github) and `services`, `devloop_proposals` (mctl) with per-source `collected_at` and `method`, `stale` only when present, no `per_repo`;
  - `overview` from `ui.heroName`, `heroEyebrow`, `heroThesis`, `heroSubline`, `navHome`, `navWork`, `navApproach`, `navColophon`;
  - `release` from `package.json`;
  - canonical serialisation with keys sorted recursively and a trailing newline, no timestamps added.

  Add `/public/mcp-catalog.json` and `/worker/generated/` to `.gitignore`. — DoD: running the script twice produces identical bytes, and neither generated file is tracked.

- [ ] 4. **`public/llms.txt`.** Add it with the exact text of requirements.md Appendix B, ending with one newline. — DoD: the file is byte-equal to Appendix B.

- [ ] 5. **Worker copy and schemas** (depends on 3). Add:
  - `worker/src/copy.mjs`: `SERVER_NAME = 'dmitriimashkov-portfolio'`, `INSTRUCTIONS` and `TOOL_DESCRIPTIONS`, all character for character from requirements.md Appendix A;
  - `worker/src/schemas.mjs`: the four `inputSchema`s (`type: object`, `additionalProperties: false`; `lang` enum `en`/`ru`; `group` enum `platform`/`product`; `slug` required string `^[a-z0-9-]+$`), the four `outputSchema`s matching requirements R19 to R24, and a hand-written `validateInput(tool, args)`. It must not use Ajv, `new Function` or `eval`;
  - `worker/src/result.mjs`: `ok(payload)` and `toolError(code)`.

  — DoD: the modules import under `node` with no network access.

- [ ] 6. **Tools and server** (depends on 5). Add:
  - `worker/src/tools.mjs`: `overview`, `listProjects`, `getProject` and `metrics` over the catalog parsed once from `CATALOG_JSON`, with `content_digest = CONTENT_DIGEST`;
  - `worker/src/server.mjs`: `createServer()`, which builds a low-level SDK `Server` with server name and version (= `release`), `instructions`, and `capabilities.tools`. Its `tools/list` handler returns the four tools with the four annotations, `inputSchema` and `outputSchema`. Its `tools/call` handler maps an unknown tool to `McpError(InvalidParams)`, invalid input to `toolError('invalid_arguments')`, and an unknown slug to `toolError('not_found')`. If the SDK's `Server` accepts `jsonSchemaValidator`, pass the Workers-safe validator.

  — DoD: unit calls return results matching the output schemas.

- [ ] 7. **Guards and entry** (depends on 6). Add `worker/src/guards.mjs` and `worker/src/index.mjs` (`export default { fetch(request, env, ctx) }`), implementing the fixed pipeline in design.md "Worker request pipeline":
  1. route: exact host `dmitriimashkov.com`, path `/mcp` or `/mcp/`, else a Worker 404;
  2. 405 with `Allow: POST`;
  3. 400 `credentials_not_accepted`;
  4. 403 `origin_not_allowed`;
  5. rate limit via `env.MCP_RATE_LIMIT.limit({ key: CF-Connecting-IP })`, giving 429, or 503 when the binding is missing;
  6. 413 by declared and by actual length (8192 bytes);
  7. 400 parse error;
  8. 202 with an empty body for notification- or response-only bodies;
  9. a fresh `Server` and `WebStandardStreamableHTTPServerTransport({ sessionIdGenerator: undefined, enableJsonResponse: true })` per request, then strip `Mcp-Session-Id` and `Set-Cookie`.

  Add `Cache-Control: no-store` and `X-Content-Type-Options: nosniff` to every response. Make no outbound `fetch(` call anywhere under `worker/src/`. — DoD: tests T2 to T5 pass.

- [ ] 8. **Worker config.** Add `worker/wrangler.json` exactly as in design.md: `name` `portfolio-mcp`, `main` `src/index.mjs`, `compatibility_date`, `workers_dev: false`, `preview_urls: false`, and one `ratelimits` entry `MCP_RATE_LIMIT` with `simple: { limit: 60, period: 60 }`. Add no routes, no other bindings and no `vars`. Keep `nodejs_compat` only if the bundle needs it. — DoD: T6 passes, and `npx wrangler@<pinned> deploy --dry-run --config worker/wrangler.json` bundles locally (implementer check, not a test).

- [ ] 9. **Post-build checks** (depends on 3, 4). In `scripts/check-dist.mjs`, add `checkMcpArtifacts()`:
  - `dist/mcp-catalog.json` is byte-equal to `public/mcp-catalog.json` and to `CATALOG_JSON`, and its SHA-256 equals `CONTENT_DIGEST`;
  - `dist/llms.txt` is byte-equal to `public/llms.txt`.

  Rule (a), no `.js` in `dist/`, stays as is. Extend `test/check-dist.test.ts` if it enumerates the checks. — DoD: `npm run build && node scripts/check-dist.mjs` exits 0; corrupting either dist file makes it exit 1.

- [ ] 10. **Wire tests** (depends on 3 and 7). In `package.json`:
  - add `"mcp-catalog": "node scripts/build-mcp-catalog.mjs"`;
  - prefix `test` with `node scripts/build-mcp-catalog.mjs &&`;
  - append the new `test/mcp-*.test.ts` files to the explicit `node --test` list.

  `build.yml` already runs `npm run build`, which runs `prebuild` and so `npm test`. Change it only if a new test needs it. Do not edit `release-please.yml` or `claude-review.yml`. — DoD: `npm test` runs every new test with no network access.

- [ ] 11. **Deploy workflow.** Add `.github/workflows/deploy-mcp-worker.yml` as in design.md:
  - triggers `release: types: [published]` and `workflow_dispatch` with required input `rollback_version_id`;
  - `permissions: contents: read`; a non-cancelling concurrency group; `WRANGLER_VERSION` set to an exact `x.y.z`.
  - **deploy job** (`if: github.event_name == 'release'`, `environment: cloudflare-production`):
    1. check out `github.event.release.tag_name` with `persist-credentials: false`;
    2. assert HEAD equals the tag's commit;
    3. node 26, `npm ci --no-audit --no-fund`;
    4. `node scripts/build-mcp-catalog.mjs` and record the expected digest;
    5. `npx --yes wrangler@$WRANGLER_VERSION deploy --config worker/wrangler.json` with `CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}` and `CLOUDFLARE_ACCOUNT_ID: ${{ vars.CLOUDFLARE_ACCOUNT_ID }}`;
    6. a bounded digest loop (at most 20 minutes) comparing the Worker's `portfolio_overview.content_digest` over `https://dmitriimashkov.com/mcp`, the SHA-256 of `https://dmitriimashkov.com/mcp-catalog.json?sha=$GITHUB_SHA` and the expected digest, ending in `::error::` naming all three on mismatch or timeout.
  - **rollback job** (`if: github.event_name == 'workflow_dispatch'`, same environment): validate the input through `env` against a version-id regex, then `npx --yes wrangler@$WRANGLER_VERSION rollback "$VERSION_ID" -y`. No site build and no gitops dispatch.

  Add no route command anywhere. — DoD: T8 passes.

- [ ] 12. **ADR-0007.** Write `src/content/adr/0007-public-mcp-on-a-worker.md` in the form of ADR-0006: `id: 7`, `title.{en,ru}`, `status: accepted`, `date`, `visibility: public`, bilingual sections. Content:
  - Context, Drivers, Decision;
  - Alternatives: a service in the cluster, an njs handler inside nginx;
  - the token and route model: Editor on `portfolio-mcp` only, two exact owner-managed routes `dmitriimashkov.com/mcp` and `dmitriimashkov.com/mcp/`, no wildcard;
  - the rate-limit caveat: approximate, counted per Cloudflare location, an abuse brake not a strict global quota;
  - the Workers Free limits relied on: 100,000 requests per day, 10 ms CPU per invocation;
  - Consequences and Revisit criteria.

  — DoD: `test/adr.test.ts` and the content schema pass; T9 passes.

- [ ] 13. **Runbook.** Write `docs/mcp-worker.md` covering:
  - the owner prerequisites;
  - what a release does;
  - the post-deploy digest check and how to read its failure;
  - rollback via `workflow_dispatch` with a version id from `wrangler versions list` or the dashboard;
  - confirming the routes, `workers.dev` and preview URLs are off;
  - the same rate-limit caveat as the ADR.

  — DoD: T9 passes.

## Tests

All new test files are `test/mcp-*.test.ts`, run by `node --test` inside `npm test`, offline.

- [ ] T1. `test/mcp-catalog.test.ts` (AC5, AC6, AC7):
  - the generated catalog has every slug from `src/content/projects/*.en.md` exactly once, in `EXPECTED_PROJECTS` order from `test/support/expected-projects.ts`;
  - each metric's `collected_at` and `method` equal its source's in `src/data/metrics.json`; the keys are exactly the five named; `per_repo` is absent;
  - generating twice gives identical bytes; `public/mcp-catalog.json` equals `CATALOG_JSON`; `CONTENT_DIGEST` is its SHA-256;
  - the bytes contain neither `content_digest` nor a build timestamp;
  - `buildCatalog` over a fixture directory holding one `private: true` project without `repo` gives a `getProject` result whose keys are a subset of `{slug, name, group, summary, stack, page_url, highlights, links, private}`, with no `repo_url`, `order` or `lang`; real projects use the same whitelist;
  - a body line that is not a bullet makes the builder throw.
- [ ] T2. `test/mcp-worker.test.ts` (AC1, AC11):
  - the official SDK `Client` with `StreamableHTTPClientTransport` and a custom `fetch` that calls `worker.fetch(new Request(...), { MCP_RATE_LIMIT: stub(success=true) }, ctx)`. Requests go to `https://dmitriimashkov.com/mcp`, with no `Origin`, `Authorization` or `Cookie`.
  - the client runs `connect` (initialize) and then `listTools`: exactly the four names, each with the four annotations, `outputSchema` and the Appendix A description;
  - then `portfolio_list_projects`, then `portfolio_get_project` with the first listed slug. The `structuredContent` validates with Ajv against the declared `outputSchema`, and `page_url === 'https://dmitriimashkov.com/work/#' + slug`;
  - server info name `dmitriimashkov-portfolio`; instructions equal Appendix A;
  - every tool result for the real catalog, in `en` and `ru` (and each `group` filter), serialised, is at most 65536 bytes;
  - `portfolio_overview` fields equal the `ui.ts` values; `portfolio_metrics` returns the five keys.
- [ ] T3. `test/mcp-guards.test.ts` (AC2, AC4, AC10), one assertion per row:
  - GET gives 405 with `Allow: POST`;
  - `Authorization` gives 400, and `Cookie` gives 400;
  - `Origin: https://evil.example` gives 403, and `Origin: null` gives 403;
  - `Origin: https://dmitriimashkov.com` gives 200, and no `Origin` gives 200;
  - `Content-Length: 9000` gives 413, and an actual 9000-byte body with a lying or absent length gives 413;
  - malformed JSON gives 400;
  - a stub with `success: false` gives 429;
  - a request with `Authorization` or a bad `Origin` and a counting stub leaves the stub's `limit()` call count at 0 (the rate limit runs after those guards);
  - hosts `labs-portfolio.mctl.ai` and `www.dmitriimashkov.com`, and paths `/mcp-other`, `/mcp/x` and `/`, give 404 with the Worker's JSON body. A `globalThis.fetch` spy is never called.
- [ ] T4. `test/mcp-protocol.test.ts` (AC3, AC8, AC9):
  - `initialize` with `2025-03-26`, `2025-06-18` and `2025-11-25` succeeds and echoes a supported version;
  - `initialize` with `2099-01-01` succeeds with a supported version;
  - a `tools/list` and a `server/discover` request with `MCP-Protocol-Version: 2026-07-28` and no handshake give a JSON-RPC `error` body with status below 500;
  - a `notifications/initialized` body gives 202 with an empty body;
  - a request gives `content-type` `application/json`;
  - no response in this file or in T2/T3 carries `mcp-session-id` or `set-cookie`, or a `text/event-stream` content type;
  - unknown slug gives `isError: true` with `{"error":{"code":"not_found"}}`;
  - unknown tool gives JSON-RPC error `-32602`;
  - an extra input property (for example `{"lang":"en","x":1}`) and `lang: "de"` give `isError: true` with `invalid_arguments`;
  - the pinned SDK's `SUPPORTED_PROTOCOL_VERSIONS` includes the three versions.
- [ ] T5. Also in `test/mcp-protocol.test.ts`: each of the scenarios in T3 and T4 has status below 500.
- [ ] T6. `test/mcp-config.test.ts` (AC12):
  - `worker/wrangler.json` parses;
  - `name` is `portfolio-mcp`, `workers_dev === false`, `preview_urls === false`;
  - no `route` or `routes` key, and no `kv_namespaces`, `d1_databases`, `r2_buckets`, `durable_objects`, `vars`, `secrets`, `services` or `queues` key;
  - exactly one `ratelimits` entry with `limit` 60 and `period` 60;
  - no file under `worker/src/` matches `/\bfetch\s*\(/`.
- [ ] T7. `test/mcp-llms.test.ts` (AC14): `public/llms.txt` equals Appendix B byte for byte, and no file under `public/` ends in `.js`. The `dist/` side is enforced post-build by `scripts/check-dist.mjs` (task 9), which the Docker build in `build.yml` runs.
- [ ] T8. `test/mcp-workflow.test.ts` (AC13), in the style of `test/weekly-refresh-workflow.test.ts` (text assertions and a step splitter):
  - the triggers are exactly `release: types: [published]` and `workflow_dispatch` with a required `rollback_version_id`;
  - both jobs declare `environment: cloudflare-production`; top-level `permissions: contents: read`;
  - the deploy checkout uses `ref: ${{ github.event.release.tag_name }}` with `persist-credentials: false`, and a step asserts HEAD equals the tag commit;
  - `wrangler@` is pinned to an exact `\d+\.\d+\.\d+`;
  - the deploy step uses `--config worker/wrangler.json`, `secrets.CLOUDFLARE_API_TOKEN` and `vars.CLOUDFLARE_ACCOUNT_ID`;
  - a digest step fetches `https://dmitriimashkov.com/mcp-catalog.json`, calls `https://dmitriimashkov.com/mcp`, is bounded, and exits non-zero on mismatch;
  - the rollback job is gated on `workflow_dispatch`, runs `wrangler@... rollback`, passes the input through `env`, and contains no `npm run build`, no `release-deploy` and no checkout of site build steps;
  - no step contains `route`, `wrangler triggers` or `--routes`;
  - `release-please.yml` still has no reference to `deploy-mcp-worker`, showing that the file is unedited by intent.
- [ ] T9. Extend `test/adr.test.ts` coverage, or add assertions in `test/mcp-config.test.ts`:
  - ADR-0007 exists with `visibility: public`, both language blocks, mentions of "cluster", "njs", "Editor", "per Cloudflare location" (or equivalent), "100,000" and "10 ms", and a Revisit section;
  - `docs/mcp-worker.md` contains deploy, digest check and rollback sections.

## Rollback

- **Worker only:** run the `deploy-mcp-worker` workflow by hand with `rollback_version_id` set to the previous version (from `wrangler versions list` or the Cloudflare dashboard). This runs `wrangler rollback` and does not touch the site.
- **Take the endpoint offline entirely:** the owner detaches the two routes `dmitriimashkov.com/mcp` and `dmitriimashkov.com/mcp/` in the Cloudflare dashboard. `/mcp` then falls back to the site's 404 exactly as before this cycle. The token cannot do this, by design.
- **Site:** the only site changes are two static files (`llms.txt`, `mcp-catalog.json`) and build-time scripts. Revert the merge commit and release, or use `mctl_rollback_service(team=labs, component=portfolio)` to the previous tag. nginx, the image and the CSP are unchanged, so a site rollback cannot affect the Worker, and the reverse holds too.
- **Stop releases deploying the Worker:** revert or disable `.github/workflows/deploy-mcp-worker.yml`, or remove the `CLOUDFLARE_API_TOKEN` environment secret, which makes the job fail without effect.
