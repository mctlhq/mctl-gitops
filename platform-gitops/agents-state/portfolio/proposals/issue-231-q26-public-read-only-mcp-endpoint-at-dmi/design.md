# Design: issue-231-q26-public-read-only-mcp-endpoint-at-dmi

## Current state

- **Site.** A static Astro site (`astro.config.mjs`, `src/pages/*.astro`) served by nginx (`nginx.conf`, `Dockerfile` on `nginx/nginx-unprivileged:1.31.9-alpine`).
  - `location /` serves files from `dist/` with `Cache-Control: no-cache` and `try_files $uri $uri/index.html $uri.html =404`. Any file placed in `public/` (for example `public/robots.txt`) is therefore served as-is with no nginx change.
  - `gzip_types` already includes `text/plain` and `application/json`.
  - There is no `/mcp` or `/llms.txt` today.
- **Projects.** `src/content/projects/<slug>.{en,ru}.md`, nine slugs, eighteen files.
  - The frontmatter schema is `projectsSchema` in `src/content.config.ts`: `slug`, `lang`, `name`, `group` (`platform` or `product`), `order`, `repo?`, `private?`, `stack[]`, `summary` (one line) and `links[]?` (`label`, `url`). Bodies are bullet lists only; a scan found no non-bullet body line in any file.
  - `checkProjectParity` enforces EN/RU agreement on `group`, `order`, `repo`, `private`, `stack` and link URLs.
  - No project currently sets `private: true`.
- **`/work/` order.** `src/pages/work.astro` renders the `platform` group, then the `product` group, each `.sort((a, b) => a.data.order - b.data.order)`. `test/support/expected-projects.ts` pins that order: mctl-api, mctl-gitops, mctl-agents, mctl-portal, mctl-design, mctl-telegram, seerrsense, mctl-academy, mctl-loyalty.
- **Card.** `src/components/ProjectCard.astro` renders `<article id={en.data.slug}>`, so `/work/#<slug>` anchors already work. The card shows:
  - `en.data.name` on both language sides;
  - the EN and RU `summary`;
  - stack chips, mapped through `chipRu()` from `src/i18n/ui.ts` on the RU side;
  - the repo link, when `repo` is set;
  - `links[]`, with the RU label taken from the same index;
  - per-repo commit and release metrics with the snapshot date, when `repo` is set;
  - a "private repo" chip when `private` is set;
  - the body bullets inside `Details`.
- **Copy.** `src/i18n/ui.ts` exports `ui` with `heroName`, `heroEyebrow`, `heroThesis`, `heroSubline`, `navHome`, `navWork`, `navApproach` and `navColophon` as `{en, ru}` pairs. It also exports `chipRu` and `chipIsKnown`. `scripts/check-dist.mjs` already imports `../src/lib/*.ts` from `.mjs` under Node 26 type stripping, which is the precedent for `scripts/build-mcp-catalog.mjs` importing `src/i18n/ui.ts`.
- **Metrics.** `src/data/metrics.json` has `generated_at` and `sources.github` (`collected_at`, `method`, `repos`, `commits`, `releases`, `per_repo`) and `sources.mctl` (`collected_at`, `method`, `services`, `devloop_proposals`, `stale`). `scripts/snapshot-metrics.mjs` rewrites it weekly (`.github/workflows/weekly-refresh.yml`).
- **Tests.** `npm test` (in `package.json`) runs `scripts/check-no-metrics.mjs`, `scripts/check-contrast.mjs` and then an explicit list of `node --test test/*.test.ts` files.
  - The tests are dependency-free and use no YAML parser: `test/projects.test.ts` reads frontmatter with a regex.
  - Workflow tests (`test/weekly-refresh-workflow.test.ts`) assert on the YAML text with a step splitter.
  - `prebuild` is `npm run vendor && npm test`, so tests run before `astro build` and cannot see `dist/`. Post-build checks live in `scripts/check-dist.mjs`, which the `Dockerfile` runs after `npm run build`. Its rule (a) is that no file under `dist/` ends in `.js`.
- **CI.** `.github/workflows/build.yml` runs `npm ci`, `npm run build` and `scripts/check-links.mjs`, then a Docker build. The Docker build runs `check-dist.mjs`.
- **Releases.** `.github/workflows/release-please.yml` (reserved) creates the release with a token minted from the `mctl-agents` App and dispatches mctl-gitops `release-deploy` for the site. `.github/workflows/journal-closure.yml` already uses `on: release: types: [published]` and acts on those releases. That is the repository's precedent that an App-created release raises a workflow event; `GITHUB_TOKEN`-created events would not.
- **Rules.** `AGENTS.md` already contains the exception sentence: the Worker `portfolio-mcp` serving `dmitriimashkov.com/mcp` (#231) is deployed and rolled back only by this repository's release-triggered workflow in the protected `cloudflare-production` environment, with owner-managed routes and a token scoped to that Worker.
- **ADRs and journal.**
  - `src/content/adr/` holds 0001 to 0006 (for example `0006-browser-verified-security-headers.md`), each with frontmatter `id`, `title.{en,ru}`, `status`, `date` and `visibility`, and body sections as `<span class="l en">`/`<span class="l ru">` headings with `<div class="l en">`/`<div class="l ru" lang="ru">` blocks.
  - Journal entries (`src/content/journal/2026-11-06-q25-agent-trailer-check.md`) follow `docs/journal.md`. The newest is Q25, and none is `in_progress`.

Deployed state checked:

- `mctl_get_service_status(team=labs, service=portfolio)`: ArgoCD app `labs-portfolio` is Synced and Healthy, project `apps`, image tag `0.1.62`, component type `base-service`, port 80. That matches `package.json` `version` `0.1.62`.
- `$MCTL_GITOPS_ROOT/services/labs/portfolio/values.yaml` (`/workdir/mctl-gitops/platform-gitops/services/labs/portfolio/values.yaml`): image `ghcr.io/mctlhq/portfolio:0.1.62` pinned by digest, `containerPort: 8080`. Ingress hosts are `labs-portfolio.mctl.ai` and `dmitriimashkov.com`. No env var or path routing that relates to `/mcp`.
- Cloudflare zone, Worker, routes, API token and the GitHub environment `cloudflare-production` were **not observable** from this run: there is no Cloudflare MCP or GitHub settings access. Their existence is an owner prerequisite and is recorded under Open questions, not assumed.
- The live 404 for `POST /mcp` and `GET /llms.txt` was not re-fetched here. It is taken from the issue's verified baseline dated 2026-12-07.

## Proposed solution

### Layout

```
worker/
  wrangler.json            Worker config (no routes, no bindings except ratelimits)
  src/index.mjs            entry: export default { fetch(request, env, ctx) }
  src/guards.mjs           route, method, credential, origin, rate-limit, size, JSON guards
  src/server.mjs           builds a fresh low-level MCP Server per request, registers 4 tools
  src/tools.mjs            pure tool implementations over the parsed catalog
  src/schemas.mjs          input/output JSON Schemas + tiny input validator
  src/result.mjs           ok(payload) / toolError(code) result helpers
  src/copy.mjs             SERVER_NAME, INSTRUCTIONS, TOOL_DESCRIPTIONS (Appendix A text)
  generated/catalog.mjs    GENERATED, gitignored: export const CATALOG_JSON, CONTENT_DIGEST
scripts/build-mcp-catalog.mjs
public/llms.txt
public/mcp-catalog.json    GENERATED, gitignored
.github/workflows/deploy-mcp-worker.yml
docs/mcp-worker.md
src/content/adr/0007-public-mcp-on-a-worker.md
src/content/journal/2026-12-07-q26-public-read-only-mcp.md
test/mcp-catalog.test.ts, test/mcp-worker.test.ts, test/mcp-guards.test.ts,
test/mcp-protocol.test.ts, test/mcp-config.test.ts, test/mcp-workflow.test.ts,
test/mcp-llms.test.ts
```

The Worker is written as plain `.mjs` (like `scripts/*.mjs`), so `node --test`
imports it directly and `wrangler` bundles it without a TypeScript step.

### Catalog generation (`scripts/build-mcp-catalog.mjs`)

- **Exports.** `buildCatalog({ projectsDir, metrics, ui, version })` is a pure function returning a plain object. `serializeCatalog(obj)` is canonical JSON: keys sorted recursively, two-space indent, trailing `\n`. Run as a script, it reads:
  - `src/content/projects/*.md`, with frontmatter parsed by the `yaml` package (new devDependency). The body is split into `highlights[]` from lines starting `- `. Any other non-blank body line throws, so a future body shape cannot be silently dropped.
  - `src/data/metrics.json`;
  - `ui`, `chipRu` from `src/i18n/ui.ts`;
  - `version` from `package.json`.
- **Outputs.** Writes the same bytes to `public/mcp-catalog.json` and writes `worker/generated/catalog.mjs` as:
  ```js
  export const CATALOG_JSON = "<the bytes as a JSON string literal>";
  export const CONTENT_DIGEST = "<sha256 hex of those bytes>";
  ```
  Embedding the string avoids JSON re-serialisation drift and needs no wrangler module rule.
- **Catalog shape** (no digest inside, no timestamps other than those copied from `metrics.json`):
  ```
  { release, site: { site_url, mcp_url, llms_txt_url,
                     pages: [{ key, path }] },
    overview: { en: {name, role, thesis, subline, pages:[{title,url}]}, ru: {...} },
    projects: [ { slug, group, page_url, repo_url?, private,
                  en: { name, summary, stack[], highlights[], links[] },
                  ru: { ... } } ],            // in /work/ order
    metrics: { snapshot_generated_at, items: [ {key, value, source, method,
                                                collected_at, stale?} ] } }
  ```
- **Field whitelist.** Projects are built from an explicit whitelist: `slug`, `group`, `name`, `summary`, `stack`, the body bullets, `repo` and `links`, plus `private` coerced to a boolean. `order` is used only to sort and is not emitted, and `lang` is never emitted. The RU side mirrors the card:
  - `name` = EN `name`;
  - `stack` = `chipRu(chip)`;
  - link label = RU label at the same index, falling back to the EN label.
- **Metrics.** `metrics.items` is exactly `[repos, commits, releases]` from `sources.github` and `[services, devloop_proposals]` from `sources.mctl`, with each source's `collected_at` and `method`. `stale` is copied only when present. `per_repo` is never read.
- **Determinism.** No `Date.now()`, no paths, no environment. Files are read in sorted order and the output is sorted as `/work/` sorts. Generating twice yields identical bytes (tested).
- **Wiring.**
  - `package.json`: a new `"mcp-catalog": "node scripts/build-mcp-catalog.mjs"`.
  - `test` becomes `node scripts/build-mcp-catalog.mjs && node scripts/check-no-metrics.mjs && ... && node --test <existing list> test/mcp-*.test.ts`. The generated files then exist before any test imports the Worker, and `prebuild` (which runs `npm test`) generates `public/mcp-catalog.json` before `astro build` copies `public/` into `dist/`.
  - `.gitignore` gains `/public/mcp-catalog.json` and `/worker/generated/`. These must not be committed: `weekly-refresh.yml` changes only `src/data/metrics.json`, and `release-please.yml`'s snapshot-only classifier treats any other changed path as "not snapshot-only". Committing generated files would end automatic snapshot releases.
  - `check-no-metrics.mjs` scans only `src/pages`, `src/components` and `src/layouts`, so the Worker's numeric constants (8192, 60, 65536) are outside its scope and need no allowance.

### Worker request pipeline (`worker/src/index.mjs`)

The order is fixed and every early answer is a JSON body `{"error":{"code":...}}`, except 202, which has no body. Every response gets `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.

1. **Route** (`guards.mjs:matchRoute`): `new URL(request.url)`. If the hostname is not `dmitriimashkov.com`, or the pathname is not `/mcp` or `/mcp/`, answer 404 `not_found`. The Worker never calls `fetch(request)`, so nothing reaches the origin.
2. **Method:** not `POST` gives 405 with `Allow: POST`. This also refuses `GET` SSE streams, so `text/event-stream` can never be produced.
3. **Credentials:** an `Authorization` or `Cookie` header gives 400 `credentials_not_accepted`.
4. **Origin:** an absent header passes, and exactly `https://dmitriimashkov.com` passes. Anything else, including `null`, gives 403 `origin_not_allowed`.
5. **Rate limit:** `const { success } = await env.MCP_RATE_LIMIT.limit({ key: request.headers.get('CF-Connecting-IP') ?? 'unknown' })`. `!success` gives 429 `rate_limited` with `Retry-After: 60`. A missing binding gives 503 `rate_limit_unavailable` (fail closed; never 500).
6. **Size:** a declared `Content-Length` over 8192 gives 413. The body is then read through the stream with a running byte counter, and the read aborts with 413 once it passes 8192 bytes.
7. **JSON:** `JSON.parse` failure gives 400 with JSON-RPC `{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Parse error"}}`.
8. **Notifications only:** if the parsed body (a single message or an array) contains no element with both `method` and `id`, answer `202 Accepted` with an empty body. The SDK is never invoked for it, which makes AC3 independent of SDK internals.
9. **MCP:** build a fresh `Server` and a fresh `WebStandardStreamableHTTPServerTransport({ sessionIdGenerator: undefined, enableJsonResponse: true })` from `@modelcontextprotocol/sdk`, connect them, and call `transport.handleRequest(request, { parsedBody })`. Before returning, the response has any `Mcp-Session-Id` and `Set-Cookie` headers deleted as a belt-and-braces measure.
   - The SDK answers `application/json` for requests.
   - It negotiates the protocol version: a supported requested version is echoed, and an unknown or newer one is answered with `LATEST_PROTOCOL_VERSION`.
   - It rejects an unsupported `MCP-Protocol-Version` header on a non-initialize request with a 400 JSON-RPC error. That covers R11.
   - In stateless mode it serves `tools/list` and `tools/call` without a prior `initialize` on that request.
   - The SDK version is pinned to the one whose `SUPPORTED_PROTOCOL_VERSIONS` contains `2025-11-25`, `2025-06-18` and `2025-03-26`, and a test asserts this.
   - A thrown error anywhere in step 9 is caught and answered as a JSON-RPC `-32603` error with status 500 only for genuine internal faults. The tests assert that none of the listed scenarios reaches that path.

Low-level `Server` rather than `McpServer`: tool schemas are hand-written JSON
Schemas with `additionalProperties: false`. `McpServer.registerTool` with a
zod raw shape strips unknown keys rather than rejecting them, and compiling
schemas with Ajv at runtime needs `new Function`, which Workers forbid. Input
validation is a small hand-written checker in `schemas.mjs`: an object type,
the allowed keys, enums for `lang` and `group`, and `slug` as a non-empty
string matching `^[a-z0-9-]+$`. Inputs are three tiny shapes, so this is less
code and less CPU than a general validator. If the pinned SDK's `Server`
constructor accepts a `jsonSchemaValidator` option, pass the SDK's Workers-safe
validator (`@modelcontextprotocol/sdk/validation/cfworker`) so no Ajv compile
path exists in the bundle. The reviewer's CPU-time step confirms the result.

Server construction (`server.mjs`):

- `new Server({ name: 'dmitriimashkov-portfolio', version: catalog.release }, { capabilities: { tools: {} }, instructions: INSTRUCTIONS })`.
- `ListToolsRequestSchema` returns the four tool definitions: name, description from `copy.mjs`, `inputSchema`, `outputSchema`, and `annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false }`.
- `CallToolRequestSchema`:
  - an unknown tool name throws `McpError(ErrorCode.InvalidParams)` (-32602);
  - invalid arguments return `toolError('invalid_arguments')`;
  - otherwise it dispatches to `tools.mjs`.
- The catalog is parsed once per isolate (`JSON.parse(CATALOG_JSON)` at module scope), which is not request state. `content_digest` is `CONTENT_DIGEST`.

`result.mjs`:
- `ok(p) = { content: [{ type: 'text', text: JSON.stringify(p) }], structuredContent: p }`.
- `toolError(code) = { isError: true, content: [{ type: 'text', text: JSON.stringify(e) }], structuredContent: e }` with `e = { error: { code } }`.

The `outputSchema` of `portfolio_get_project` is a `oneOf` the error shape
satisfies. Without that, the SDK client's output validation rejects
`isError` results. Alternatively, rely on the spec rule that `isError` results
are exempt; the test pins whichever the pinned SDK client accepts.

### Tools (`tools.mjs`)

- **`overview(lang)`:** `catalog.overview[lang]` plus `site_url`, `mcp_url`, `llms_txt_url`, `release` and `content_digest`.
- **`listProjects(lang, group?)`:** maps `catalog.projects` (already in `/work/` order) to `{slug, name, group, summary, stack, page_url}` and filters by `group`.
- **`getProject(slug, lang)`:** the list fields plus `highlights`, `links`, `private`, and `repo_url` only when the catalog has it. An unknown slug returns `toolError('not_found')`.
- **`metrics()`:** `{ metrics: catalog.metrics.items, snapshot_generated_at }`.

### `wrangler.json`

```json
{
  "name": "portfolio-mcp",
  "main": "src/index.mjs",
  "compatibility_date": "<date of implementation>",
  "compatibility_flags": ["nodejs_compat"],
  "workers_dev": false,
  "preview_urls": false,
  "ratelimits": [
    { "name": "MCP_RATE_LIMIT", "namespace_id": "2311", "simple": { "limit": 60, "period": 60 } }
  ]
}
```

`nodejs_compat` is a flag, not a binding. It is needed only if the pinned SDK
imports Node built-ins. If the bundle builds without it, drop it and keep the
test in sync. There are no `routes`, `vars`, `kv_namespaces`, `d1_databases`,
`r2_buckets` or `durable_objects`, and no secrets.

### `public/llms.txt`

`public/llms.txt` holds the exact text of Appendix B in requirements.md. Astro
copies it to `dist/llms.txt`, and nginx serves it through `location /` as
`text/plain` with `no-cache`. No nginx change is needed.

### `scripts/check-dist.mjs` additions

The script gains `checkMcpArtifacts()`:

- `dist/mcp-catalog.json` exists and is byte-equal to `public/mcp-catalog.json` and to `CATALOG_JSON` imported from `worker/generated/catalog.mjs`;
- its SHA-256 equals `CONTENT_DIGEST`;
- `dist/llms.txt` is byte-equal to `public/llms.txt`.

The existing no-`.js` rule (a) already covers `dist/`. These checks run in the
Docker build, which is the existing post-build gate.

### Deploy workflow (`.github/workflows/deploy-mcp-worker.yml`)

```yaml
name: deploy-mcp-worker
on:
  release:
    types: [published]
  workflow_dispatch:
    inputs:
      rollback_version_id:
        description: 'Worker version id to roll back to (wrangler versions list)'
        required: true
permissions:
  contents: read
concurrency:
  group: deploy-mcp-worker-${{ github.repository }}
  cancel-in-progress: false
env:
  WRANGLER_VERSION: <exact x.y.z>
jobs:
  deploy:
    if: ${{ github.event_name == 'release' }}
    environment: cloudflare-production
    steps:
      - checkout  ref: ${{ github.event.release.tag_name }}, persist-credentials: false
      - assert HEAD == the tag's commit (git rev-parse "refs/tags/$TAG^{commit}")
      - setup-node 26; npm ci --no-audit --no-fund
      - node scripts/build-mcp-catalog.mjs; record EXPECTED=sha256(public/mcp-catalog.json)
      - npx --yes wrangler@$WRANGLER_VERSION deploy --config worker/wrangler.json
        env: CLOUDFLARE_API_TOKEN: secrets.CLOUDFLARE_API_TOKEN,
             CLOUDFLARE_ACCOUNT_ID: vars.CLOUDFLARE_ACCOUNT_ID
      - verify digest: loop for at most 20 minutes (40 x 30 s):
          SITE = sha256(curl -fsS "https://dmitriimashkov.com/mcp-catalog.json?sha=$GITHUB_SHA")
          WORKER = POST https://dmitriimashkov.com/mcp tools/call portfolio_overview
                   -> .result.structuredContent.content_digest
          success when WORKER == SITE == EXPECTED; else ::error:: naming all three and exit 1
  rollback:
    if: ${{ github.event_name == 'workflow_dispatch' }}
    environment: cloudflare-production
    steps:
      - validate input matches ^[0-9a-f-]{36}$ (passed via env, never interpolated into the script)
      - npx --yes wrangler@$WRANGLER_VERSION rollback "$VERSION_ID" --message "manual rollback" -y
        (no checkout of the site, no npm build, no mctl-gitops dispatch)
```

- **Trigger evidence.** The release-please action creates the release with the `mctl-agents` App token. An event created by an App token, unlike one created by `GITHUB_TOKEN`, triggers workflows, and `journal-closure.yml` already relies on exactly this. So `on: release: types: [published]` fires for every release-please tag with `release-please.yml` untouched.
- **Routes untouched.** `wrangler.json` has no `routes`, so `wrangler deploy` uploads and deploys a new version of `portfolio-mcp` and makes no route API call. Cloudflare documents that Editor on the specified Worker suffices when the deployment adds, updates or removes no route. The digest check then calls the Worker through `https://dmitriimashkov.com/mcp`. If the route were missing, nginx's HTML 404 would answer, the `jq` read would fail and the job would fail visibly. The runbook records how to confirm the routes in the dashboard.
- **Site rollout.** The site is deployed through mctl-gitops by `release-please.yml`'s `dispatch` job in parallel with this workflow. The 20-minute bound covers the image build and the ArgoCD sync. A timeout is a visible failure with both digests, never a silent pass.
- **Secrets.** The workflow uses no repository secret and no App key. `CLOUDFLARE_API_TOKEN` is an environment secret of `cloudflare-production`.

### ADR-0007 and runbook

- **ADR.** `src/content/adr/0007-public-mcp-on-a-worker.md`: `id: 7`, `status: accepted`, `date: '2026-12-07'` or the implementation date, `visibility: public`, bilingual sections as in ADR-0006. Sections:
  - Context;
  - Drivers;
  - Decision: Worker on two exact owner-managed routes; catalog from site sources; release-triggered deploy with a digest check;
  - Alternatives: a service in the cluster, an njs handler inside nginx;
  - Token and route model;
  - Rate limiting: approximate, counted per Cloudflare location, an abuse brake not a global quota;
  - Workers Free limits relied on: 100,000 requests/day, 10 ms CPU per invocation;
  - Consequences;
  - Revisit criteria: CPU over 10 ms, daily volume near 100,000, the 2026-07-28 protocol era, the need for a write tool, Cloudflare plan change.

  It must pass `test/adr.test.ts` and `src/lib/adr.ts` `checkAdrBodies`.
- **Runbook.** `docs/mcp-worker.md` covers:
  - the bootstrap prerequisites (owner);
  - what a release does;
  - reading the digest check output;
  - running the rollback dispatch and finding a version id with `wrangler versions list`;
  - confirming that the routes and `workers.dev` are off;
  - the rate-limit caveat.

### Journal

The journal entry is `src/content/journal/2026-12-07-q26-public-read-only-mcp.md` with `status: in_progress`, following `docs/journal.md`:

- `issue`, `proposal_slug: issue-231-q26-public-read-only-mcp-endpoint-at-dmi`, `visibility: public`;
- EN and RU `title` and `decided`;
- `interventions: []`, unless a human edits a non-reserved file during the cycle.

It must not name the token, the account id or any non-public hostname.

## Alternatives

1. **A service in the cluster** (a second `labs` service behind an ingress path `/mcp`). Dropped because:
   - it needs a new image, Helm values and an ingress path rule in mctl-gitops for one path;
   - it costs cluster CPU and memory for a mostly idle endpoint;
   - it moves `/mcp` routing into the ingress, which the issue rules out.

   The Worker keeps nginx and the image unchanged.
2. **An njs handler inside nginx.** Dropped because:
   - it changes `nginx.conf` and the image, both out of scope;
   - it puts JavaScript into the static-site container, against ADR-0002;
   - the official MCP SDK cannot run in njs, so protocol negotiation and the Streamable HTTP transport would be hand-rolled and untestable with the stock client.
3. **`McpServer.registerTool` with zod schemas.** Dropped for the low-level `Server` because:
   - zod raw shapes strip rather than reject unknown properties (AC8);
   - Ajv schema compilation uses `new Function`, which Workers disallow;
   - hand-written JSON Schemas also make the `inputSchema`/`outputSchema` in `tools/list` exactly what tests assert.
4. **Committing the generated catalog.** Dropped because the weekly snapshot PR would then touch a second file, and `release-please.yml`'s snapshot-only classifier (reserved, not editable) would stop auto-merging snapshot releases.

## Platform impact

- **No migration.** The site image, `nginx.conf`, the CSP, the ingress and `services/labs/portfolio/values.yaml` are unchanged. The site gains two static files, `llms.txt` and `mcp-catalog.json`.
- **Dependencies.**
  - `@modelcontextprotocol/sdk` (dependencies) pulls in zod and other runtime dependencies.
  - `yaml` and `ajv` (devDependencies; Ajv only in node tests).
  - `package-lock.json` is regenerated with `npm install --package-lock-only` per `AGENTS.md`.
  - `wrangler` is not a package dependency; the workflow pins an exact version.
- **Resource impact.** The Worker runs on Cloudflare's Free plan (100,000 requests/day, 10 ms CPU per invocation). The catalog is parsed once per isolate. Each request builds one small `Server` and transport.
- **Risks and mitigations.**
  - **SDK CPU above 10 ms.** Not measurable in `node --test`. Mitigation: the reviewer step reads CPU time in the dashboard; the revisit criterion is in ADR-0007.
  - **Site and Worker drift.** Mitigation: the digest check on every release, plus the byte-identity checks in `npm test` and `check-dist.mjs`.
  - **A route lost or captured too widely.** Routes stay owner-managed and exact (no wildcard). The Worker's own host and path check returns 404 for anything else.
  - **Token misuse.** The token is Editor on one Worker and lives in a protected environment secret. The workflow has `permissions: contents: read`, and the rollback input is validated before use.
  - **The rate limit is approximate per location.** It is documented as an abuse brake, not a quota.
  - **The SDK changes its stateless or JSON-response behaviour on upgrade.** Mitigation: the protocol, guard and shape tests pin the behaviour; Dependabot upgrades go through `npm test`.
  - **First release before the owner prerequisites exist.** The deploy job fails at `wrangler deploy` (no token), which is visible and harmless. The site release itself is unaffected because it is a separate workflow.

## Open questions

- The Cloudflare Worker, routes, token and `cloudflare-production` environment could not be observed from this run. The cycle assumes the owner completed issue prerequisites 2 to 4 before the first release. Only prerequisite 1, the `AGENTS.md` sentence, was confirmed in the clone.
- The on-the-wire form of a "2026-07-28 request without a handshake" is assumed to be a POST with `MCP-Protocol-Version: 2026-07-28`. Academy's `mcp-protocol.mjs` was not readable here.
- `wrangler deploy` versus `wrangler versions upload` plus `versions deploy`: this design uses `wrangler deploy` so `workers_dev` and `preview_urls` stay enforced from the config on every release. The route safety argument and the alternative are in requirements.md, Open questions.
- `wrangler` is pinned in the workflow and not tracked by Dependabot.
