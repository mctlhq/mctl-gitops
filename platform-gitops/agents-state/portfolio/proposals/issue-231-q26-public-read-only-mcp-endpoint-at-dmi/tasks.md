# Tasks: issue-231-q26-public-read-only-mcp-endpoint-at-dmi

- [ ] 1. Add dependencies.
  - DoD: `package.json` devDependencies gain `@modelcontextprotocol/sdk` `1.32.2`, `zod` `4.6.7`, `@cfworker/json-schema`, `yaml` and `wrangler`, each pinned exactly.
  - DoD: `package-lock.json` is regenerated only with `npm install --package-lock-only`. Every `@cloudflare/workerd-<platform>` and `@esbuild/<platform>` binding these packages declare is present in the lockfile, not only linux-x64.
  - DoD: `npm ci` succeeds.
- [ ] 2. Write `scripts/build-mcp-catalog.mjs` (depends on 1).
  - DoD: it exports `buildCatalog({ root })`, which returns `{ text, digest }`.
  - DoD: run as a CLI, it writes `public/mcp-catalog.json` (exactly `text`) and `worker/generated/catalog.mjs` (`CATALOG_JSON`, `CONTENT_DIGEST`), with `--public-dir` and `--worker-dir` overrides.
  - DoD: the catalog shape, `/work/` order, `{en,ru}` pairs, `highlights` taken from body bullets (any other body line fails), the private-project field rule and the canonical serialisation are exactly as in design.md section 1.
  - DoD: `.gitignore` gains `/public/mcp-catalog.json` and `/worker/generated/`.
  - DoD: `package.json` gains the script `"catalog"`, and `prebuild` becomes `npm run vendor && npm run catalog && npm test`.
- [ ] 3. Add `public/llms.txt` with the copy from design.md section 3, character for character. DoD: the file equals that block plus one trailing newline.
- [ ] 4. Write the Worker in `worker/`: `wrangler.json`, `index.mjs`, `guards.mjs`, `result.mjs`, `tools.mjs` (depends on 1, 2).
  - DoD: the guard order is host/path 404, method 405 with `Allow: POST`, credentials 400, Origin 403, rate limit 429, size 413 (declared, then actual), JSON 400, then the stateless SDK transport, as in design.md section 2.
  - DoD: the four tools carry the verbatim descriptions and server instructions from design.md section 3, the server name `dmitriimashkov-portfolio`, `READ_ONLY` annotations, strict inputs and output schemas.
  - DoD: the server uses `CfWorkerJsonSchemaValidator`.
  - DoD: the Worker makes no outbound `fetch(`, and `Set-Cookie` and `Mcp-Session-Id` are stripped from every response.
  - DoD: `wrangler.json` matches design.md: `workers_dev: false`, `preview_urls: false`, no routes, and one `ratelimits` binding (`limit` 60, `period` 60).
- [ ] 5. Edit `scripts/check-dist.mjs`: add `checkMcpCatalog()` (depends on 2, 3).
  - DoD: it fails when `dist/mcp-catalog.json` is missing, when its bytes differ from `CATALOG_JSON`, when its SHA-256 differs from `CONTENT_DIGEST`, or when `dist/llms.txt` differs from `public/llms.txt`.
  - DoD: the no-`.js` check is unchanged.
  - DoD: `test/check-dist.test.ts` covers the new function, in a pass case and a fail case.
- [ ] 6. Add `.github/workflows/mcp-worker.yml` as in design.md section 4 (depends on 4).
  - DoD: `release: types: [published]` plus `workflow_dispatch` with the input `version_id`.
  - DoD: both jobs run in `environment: cloudflare-production`, under `permissions: contents: read`, with a non-cancelling concurrency group.
  - DoD: the deploy job checks out `github.event.release.tag_name`, generates the catalog, runs the MCP tests, and runs `wrangler versions upload` then `wrangler versions deploy <id>@100% -y`.
  - DoD: the digest check polls for at most 30 minutes and fails with `::error::` on a mismatch.
  - DoD: the rollback job validates `version_id` as a UUID through `env` and runs only `wrangler versions deploy "$VERSION_ID@100%" -y`.
  - DoD: Cloudflare credentials appear only in the `env` of the upload and deploy steps.
  - DoD: `wrangler deploy` and `triggers` appear nowhere in this file, and `release-please.yml` is untouched.
- [ ] 7. Edit `.github/workflows/build.yml` (depends on 4). DoD: after `npm run build`, a step runs `npx wrangler deploy --dry-run --config worker/wrangler.json --outdir "$RUNNER_TEMP/worker-bundle"` with `WRANGLER_SEND_METRICS: "false"`. No existing step is removed or loosened.
- [ ] 8. Write the tests T1-T13 and add each new file to the explicit `node --test` list in the `package.json` `test` script (depends on 2-6). DoD: `npm test` passes locally with node 26 and reaches no network.
- [ ] 9. Write `src/content/adr/0007-public-mcp-on-a-worker.md` (depends on 4, 6).
  - DoD: Nygard form, bilingual, `visibility: public`, `status: accepted`; it passes `checkAdrBodies`.
  - DoD: it contains everything listed in design.md section 7: the decision, both alternatives, the token and route model, the rate-limit caveat (approximate, counted per Cloudflare location, an abuse brake rather than a strict global quota), 100,000 requests per day and 10 ms CPU per invocation, and the revisit criteria.
- [ ] 10. Write `docs/mcp-worker.md` (depends on 6).
  - DoD: it covers the owner prerequisites, deploy, finding the version id, the post-deploy digest check and its failure handling, rollback through `workflow_dispatch`, the environment ref rules (tags `*.*.*` and `main`) and the rate-limit caveat worded as in ADR-0007.
- [ ] 11. Add `src/content/journal/2026-12-07-q26-public-read-only-mcp-endpoint.md` (depends on 9).
  - DoD: `service: portfolio`, `issue: https://github.com/mctlhq/portfolio/issues/231`, `proposal_slug: issue-231-q26-public-read-only-mcp-endpoint-at-dmi`, `status: in_progress`, `visibility: public`.
  - DoD: title en `"Q26: A public read-only MCP endpoint"`, ru `"Q26: публичный MCP-эндпоинт только для чтения"`, with a bilingual `decided`.
  - DoD: `issue_opened_at: '2026-12-06T23:11:18Z'` and `interventions: []`.
  - DoD: the journal loader accepts the file; it is the only `in_progress` entry.
- [ ] 12. Run the full verification (depends on all). DoD: `npm run build` and `node scripts/check-dist.mjs` pass; `dist/llms.txt` and `dist/mcp-catalog.json` exist; `find dist -name '*.js'` is empty; the wrangler dry-run bundles.

## Tests

All new files go under `test/`, run by `node --test` and listed in `npm test`. Tests build the handler with `createHandler({ catalogJson, contentDigest })` from a fresh `buildCatalog()`, so they never depend on a stale generated file. The rate limiter is a stub `{ limit: async () => ({ success }) }`. Requests use `https://dmitriimashkov.com/mcp`.

- [ ] T1. `test/mcp-client.test.ts` (R1): an SDK `Client` with `StreamableHTTPClientTransport`, whose `fetch` option calls `handler.fetch(new Request(url, init), env)` and which sends no Origin, Authorization or Cookie, runs:
  - `initialize`;
  - `tools/list`, asserting the exact four names, the four annotation values on each, and that each has an `outputSchema`;
  - `portfolio_list_projects`;
  - `portfolio_get_project` with the first slug from the list.

  The final `structuredContent` is validated against the listed `outputSchema` with `@cfworker/json-schema`, and `page_url === "https://dmitriimashkov.com/work/#" + slug`.
- [ ] T2. `test/mcp-guards.test.ts` (R8-R14), one assertion per row:
  - GET returns 405 with `Allow: POST`;
  - `Authorization` returns 400 and `Cookie` returns 400;
  - `Origin: https://evil.example` and `Origin: null` each return 403;
  - `Origin: https://dmitriimashkov.com` and no Origin each return 200 for a valid `initialize`;
  - a `Content-Length` of 9000 returns 413, and a 9000-byte body with no declared length (a stream) returns 413;
  - `{not json` returns 400 `invalid_json`;
  - hosts `evil.example` and `labs-portfolio.mctl.ai` and paths `/mcp-other`, `/mcp/x` and `/` each return 404. A global `fetch` spy asserts it is never called.
- [ ] T3. `test/mcp-ratelimit.test.ts` (R12): a stub returning `success: false` gives 429. The stub records its calls, which shows that requests refused for credentials or Origin never reach `limit()` and that a valid request calls it with the `CF-Connecting-IP` key.
- [ ] T4. `test/mcp-transport.test.ts` (R2-R4): a request gives `application/json`; a body of only `notifications/initialized` gives 202 with an empty body; a body holding only a JSON-RPC response gives 202. Across every response produced in this file, none has `Mcp-Session-Id` or `Set-Cookie`, and none is `text/event-stream`.
- [ ] T5. `test/mcp-protocol.test.ts` (R5-R7): `initialize` with `2025-03-26`, `2025-06-18` and `2025-11-25` each returns a `protocolVersion` in the SDK's `SUPPORTED_PROTOCOL_VERSIONS`. `9999-01-01` and `2026-07-28` in `initialize` return a supported version, not an error. `tools/list` sent with no handshake and the header `MCP-Protocol-Version: 2026-07-28` returns a JSON-RPC `error` body with a status below 500.
- [ ] T6. `test/mcp-catalog.test.ts` (R26-R29):
  - every slug in `src/content/projects/*.md` appears exactly once in `projects`;
  - the order equals `EXPECTED_SLUGS` from `test/support/expected-projects.ts` and the order recomputed from the files' `group` and `order`;
  - each metric's `collected_at` and `method` equal its source's in `src/data/metrics.json`, and no `per_repo` key exists anywhere;
  - overview `name`, `role`, `thesis` and `subline` equal `ui.heroName`, `heroEyebrow`, `heroThesis` and `heroSubline`;
  - `release` equals `package.json` `version`.
- [ ] T7. `test/mcp-catalog-bytes.test.ts` (R26-R28, R30):
  - running the CLI twice into two temporary directories gives byte-identical outputs;
  - `public/mcp-catalog.json` equals the `CATALOG_JSON` exported by the generated `worker/generated/catalog.mjs`, which is imported dynamically from the temporary directory;
  - `CONTENT_DIGEST === sha256(bytes)`;
  - the text contains no timestamp equal to the current run's time;
  - `portfolio_overview` returns that `content_digest`.
- [ ] T8. `test/mcp-tools.test.ts` (R15-R20, R22, R24, R25):
  - descriptions and instructions equal the verbatim copy;
  - `lang` defaults to `en`, and `ru` returns the Russian name, summary and chips;
  - `group: "product"` returns only product projects, in order;
  - an unknown slug returns `isError: true` with `structuredContent` deep-equal to `{error:{code:"not_found"}}`;
  - an unknown tool, and `portfolio_get_project` with an extra property, are errors (a JSON-RPC `error` or `isError: true`) and never a success;
  - `portfolio_metrics` returns exactly the keys `repos`, `commits`, `releases`, `services` and `devloop_proposals`, with the sources `github` and `mctl`;
  - each result has its JSON text content equal to `JSON.stringify(structuredContent)`.
- [ ] T9. `test/mcp-private.test.ts` (R21): a fixture root (copied `src/` with one project marked `private: true` and no `repo`, in the manner of `test/project-card-private.test.ts`). `portfolio_get_project` for it returns keys within `{slug,name,group,summary,stack,page_url,highlights,links,private}`, with no `repo_url`. A second private fixture with `repo` includes `repo_url` and nothing else beyond the card-rendered set.
- [ ] T10. `test/mcp-size.test.ts` (R23): for the real catalog, every tool, both languages, every slug and every `group` value, `Buffer.byteLength(JSON.stringify(response))` is at most 65536.
- [ ] T11. `test/mcp-worker-config.test.ts` (R32, R33):
  - `worker/wrangler.json` parsed: `name === "portfolio-mcp"`, `workers_dev === false`, `preview_urls === false`;
  - none of `route`, `routes`, `kv_namespaces`, `d1_databases`, `r2_buckets`, `durable_objects`, `vars`, `secrets` or `services`;
  - `ratelimits` has exactly one entry, with `simple: {limit: 60, period: 60}`;
  - every file under `worker/` other than `generated/` matches no `/\bfetch\s*\(/` except the exported handler's `fetch(request, env` signature (asserted by an exact allowlist of that one line);
  - `index.mjs` imports `CfWorkerJsonSchemaValidator`.
- [ ] T12. `test/mcp-worker-workflow.test.ts` (R34, R35), in the style of `test/weekly-refresh-workflow.test.ts`:
  - triggers are exactly `release: types: [published]` and `workflow_dispatch` with the input `version_id`;
  - every job has `environment: cloudflare-production`;
  - the deploy checkout `ref` is `${{ github.event.release.tag_name }}`;
  - the step order is `versions upload`, then `versions deploy`, then the digest check;
  - the digest step fetches `https://dmitriimashkov.com/mcp-catalog.json`, uses `sha256sum`, has a bounded loop, and exits non-zero on a mismatch;
  - the rollback job runs `versions deploy "$VERSION_ID@100%"` with a UUID check and contains no `gh workflow run`, `mctl-gitops` or `release-deploy`;
  - the file contains no `wrangler deploy` and no `triggers`;
  - `CLOUDFLARE_API_TOKEN` appears only in step-level `env`;
  - `release-please.yml` contains no reference to `mcp-worker`, which shows that the trigger does not depend on editing it.
- [ ] T13. `test/llms-txt.test.ts` (R36): `public/llms.txt` equals the verbatim copy plus one trailing newline. The post-build presence of `dist/llms.txt` and the absence of `.js` are enforced by `check-dist.mjs` (task 5).

## Rollback

- **Worker only:** run `mcp-worker` through `workflow_dispatch` with the previous `version_id`, shown in the previous release run's upload step or by `wrangler versions list`. It moves 100% of traffic to that version and touches neither the site nor gitops.
- **Disable the endpoint entirely:** the owner detaches the two routes in the Cloudflare dashboard (an owner action, as with every route change). `/mcp` falls back to the site's 404 and nothing else changes.
- **Code:** revert the merge commit on a branch and release it. The site loses `llms.txt` and `mcp-catalog.json`, nginx is unchanged, and the next release's Worker deploy fails harmlessly once `worker/` is gone. To avoid that, detach the routes and delete or disable the Worker first; the owner decides.
- **Site:** `mctl_rollback_service` as for any release. The digest check of a later Worker release flags the mismatch until both are on the same tag again.
