# Q26: public read-only MCP endpoint at dmitriimashkov.com/mcp

## Context

Issue mctlhq/portfolio#231 (opened 2026-12-06T23:11:18Z, amended 2026-12-07)
asks for an anonymous, read-only, stateless MCP endpoint at
`https://dmitriimashkov.com/mcp`. With it, an AI agent can list the projects
shown on `/work/`, fetch one by `slug`, read the site's numbers with their
provenance, and hand its human a link to the published card
(`https://dmitriimashkov.com/work/#<slug>`) where the answer can be checked.
Today `POST /mcp` and `GET /llms.txt` both return the site's 404 page.

The endpoint runs as a Cloudflare Worker `portfolio-mcp` on two exact,
owner-managed routes (`dmitriimashkov.com/mcp` and `dmitriimashkov.com/mcp/`).
nginx keeps serving every page and stays static (ADR-0002 is unchanged). The
Worker and the site are built from the same source files
(`src/content/projects/*.md`, `src/data/metrics.json`, `src/i18n/ui.ts`)
through one generator, `scripts/build-mcp-catalog.mjs`. Every release deploys
both from the same tag, and a post-deploy digest comparison checks that they
agree. The guard order and the result shape follow
`mctlhq/mctl-academy` `server/academy/mcp.mjs` and `mcp-result.mjs`, which
were read for this proposal. AGENTS.md already carries the owner's exception
for this one Worker: it is deployed only by this repository's
release-triggered workflow, in the protected `cloudflare-production`
environment.

## User stories

- AS an AI agent I WANT to connect to `https://dmitriimashkov.com/mcp` without a key or login SO THAT I can answer questions about Dmitrii Mashkov's work from first-party data.
- AS an AI agent I WANT every project to carry `page_url` and every metric to carry its source, method and `collected_at` SO THAT I can give my human something checkable instead of an unsourced claim.
- AS the site owner I WANT the MCP catalog and the site built from the same files and deployed from the same tag SO THAT the site and the MCP cannot disagree, and a mismatch fails visibly.
- AS the site owner I WANT the Worker's deploy token limited to `Editor` on `portfolio-mcp`, with the routes owner-managed SO THAT a compromised workflow cannot change routes, DNS or any other Worker.
- AS the site owner I WANT a manual rollback that moves only the Worker SO THAT a bad MCP release can be undone without touching the site.

## Acceptance criteria (EARS)

### Protocol flow (issue AC 1, 3, 9)

- R1. WHEN `npm test` runs THE SYSTEM SHALL execute a test in which the official MCP SDK client (`@modelcontextprotocol/sdk` `Client` over `StreamableHTTPClientTransport`, its `fetch` routed into the Worker's fetch handler, sending no `Origin`, `Authorization` or `Cookie`) completes these steps in order:
  1. `initialize`;
  2. `tools/list`, which returns exactly `portfolio_overview`, `portfolio_list_projects`, `portfolio_get_project` and `portfolio_metrics`, each with `readOnlyHint: true`, `destructiveHint: false`, `idempotentHint: true`, `openWorldHint: false` and an `outputSchema`;
  3. `portfolio_list_projects`;
  4. `portfolio_get_project` with a `slug` taken from that list. Its `structuredContent` validates against the declared `outputSchema`, and its `page_url` is `https://dmitriimashkov.com/work/#<slug>`.
- R2. WHEN a POST body holds a JSON-RPC request THE SYSTEM SHALL answer with `Content-Type: application/json`.
- R3. WHEN a POST body holds only notifications or responses (for example `notifications/initialized`) THE SYSTEM SHALL answer `202 Accepted` with an empty body.
- R4. THE SYSTEM SHALL never return a response that carries `Mcp-Session-Id` or `Set-Cookie` or has the content type `text/event-stream`.
- R5. WHEN `initialize` names `2025-03-26`, `2025-06-18` or `2025-11-25` THE SYSTEM SHALL succeed with a protocol version the server supports.
- R6. WHEN `initialize` names an unknown or newer protocol version THE SYSTEM SHALL answer with a supported version, as the MCP specification requires, not with an error.
- R7. IF a request in the 2026-07-28 era arrives without a handshake (header `MCP-Protocol-Version: 2026-07-28`, no prior `initialize`) THEN THE SYSTEM SHALL answer with a JSON-RPC error body and a status below 500.

### Guards, in this order (issue AC 2, 4, 10)

- R8. IF the request URL's hostname is not exactly `dmitriimashkov.com`, or its pathname is not exactly `/mcp` or `/mcp/` (this includes `/mcp-other` and `/mcp/x`), THEN THE SYSTEM SHALL answer 404 from the Worker itself and never forward the request to the origin.
- R9. IF the method is not POST THEN THE SYSTEM SHALL answer 405 with `Allow: POST`.
- R10. IF an `Authorization` or a `Cookie` header is present THEN THE SYSTEM SHALL answer 400 with code `credentials_not_accepted`.
- R11. IF `Origin` is `null`, or is any value other than `https://dmitriimashkov.com`, THEN THE SYSTEM SHALL answer 403 with code `origin_not_allowed`. WHEN `Origin` is absent or exactly `https://dmitriimashkov.com` THE SYSTEM SHALL pass this guard; a valid request then gets 200.
- R12. WHEN a request has passed the host/path, method, credential and Origin guards THE SYSTEM SHALL call the Workers Rate Limiting binding (`ratelimits`, `limit` 60, `period` 60) keyed by the client address (`CF-Connecting-IP`). IF `limit()` reports `success: false` THEN THE SYSTEM SHALL answer 429 with code `rate_limited`.
- R13. IF the declared `Content-Length` exceeds 8 KiB (8192 bytes), or the body actually read exceeds 8 KiB, THEN THE SYSTEM SHALL answer 413 with code `request_too_large`.
- R14. IF the body is not valid JSON THEN THE SYSTEM SHALL answer 400 with code `invalid_json`.

### Tools (issue "Tools" section, AC 7, 8, 11)

- R15. THE SYSTEM SHALL register exactly the four tools in the table in design.md, each with the four annotations above, an `inputSchema` that rejects unknown properties, an `outputSchema`, and the description given verbatim in design.md "Copy".
- R16. WHEN `lang` is omitted THE SYSTEM SHALL use `en`. `lang` accepts only `en` or `ru`.
- R17. WHEN `portfolio_list_projects` is called THE SYSTEM SHALL return the projects in the order `/work/` renders them: group `platform` first, then `product`, each sorted by `order` ascending, as in `src/pages/work.astro`. WHEN `group` is given THE SYSTEM SHALL return only that group, keeping the same order.
- R18. THE SYSTEM SHALL set every project's `page_url` to `https://dmitriimashkov.com/work/#<slug>`.
- R19. IF `portfolio_get_project` is called with an unknown `slug` THEN THE SYSTEM SHALL return a tool result with `isError: true` and `structuredContent` `{"error":{"code":"not_found"}}`, not a protocol error.
- R20. IF an unknown tool is called, or a tool input carries a property its schema does not declare, THEN THE SYSTEM SHALL answer with an error and never with a successful result.
- R21. WHILE a project has `private: true` THE SYSTEM SHALL expose for it only fields its card in `src/components/ProjectCard.astro` renders. In particular, `repo_url` appears only when the card renders a repository link.
- R22. THE SYSTEM SHALL return every tool result's payload both as `structuredContent` and as a JSON text content item, in the shape of Academy's `ok()` and `typedError()`.
- R23. WHEN every tool result for the real catalog is serialised, in both languages and for every slug and group, THE SYSTEM SHALL keep each one at or under 64 KiB. A test fails otherwise.
- R24. `portfolio_overview` SHALL read `name`, `role`, `thesis` and `subline` from `heroName`, `heroEyebrow`, `heroThesis` and `heroSubline` in `src/i18n/ui.ts`. It adds no new prose.
- R25. `portfolio_metrics` SHALL return exactly `repos`, `commits` and `releases` (source `github`) and `services` and `devloop_proposals` (source `mctl`). Each metric carries its own source's `collected_at` and `method` from `src/data/metrics.json`, plus `stale` where the source records it. The result also carries `snapshot_generated_at` (`generated_at`). It never returns `per_repo`.

### Catalog consistency (issue AC 5, 6, "Site and Worker consistency")

- R26. THE SYSTEM SHALL generate one catalog with `scripts/build-mcp-catalog.mjs` and write the identical bytes to `public/mcp-catalog.json` (copied by Astro to `dist/mcp-catalog.json`) and to the module the Worker bundles (`worker/generated/catalog.mjs`).
- R27. THE SYSTEM SHALL make catalog generation deterministic: canonical serialisation, no build time, `release` taken from `package.json` `version`. Two generations of the same commit are byte-identical.
- R28. THE SYSTEM SHALL compute `content_digest` as the lowercase hex SHA-256 of the catalog bytes.
- R29. IF the generated catalog differs from `src/content/projects/*.md` or `src/data/metrics.json` (a slug missing or duplicated, a list order different from `/work/` order, or a metric `collected_at` different from its source's) THEN a test SHALL fail.
- R30. IF `dist/mcp-catalog.json` is not byte-identical to the catalog in `worker/generated/catalog.mjs`, or its SHA-256 differs from that module's `CONTENT_DIGEST`, THEN `scripts/check-dist.mjs` SHALL fail. That script runs after the build in the Dockerfile.
- R31. WHEN a release is published THE SYSTEM SHALL deploy the Worker from that release tag's commit. It then compares the Worker's `content_digest` with the SHA-256 of the published `https://dmitriimashkov.com/mcp-catalog.json`, polling for a bounded time (at most 30 minutes) while the site rolls out, and fails the run visibly on a mismatch or a timeout.

### Worker configuration and deploy workflow (issue AC 12, 13)

- R32. THE SYSTEM SHALL configure the Worker in `worker/wrangler.json` with `name: "portfolio-mcp"`, `workers_dev: false` and `preview_urls: false`. The file declares no `route`/`routes` and no KV, D1, R2, Durable Object or secret binding; its only binding is one `ratelimits` entry. A test asserts this from the file.
- R33. THE SYSTEM SHALL contain no outbound `fetch(` call in the Worker's entry module or in any other module under `worker/`. A test asserts this from the source.
- R34. THE SYSTEM SHALL add `.github/workflows/mcp-worker.yml`, which:
  - runs its jobs in the environment `cloudflare-production`;
  - is triggered by `release: types: [published]`;
  - checks out the release tag;
  - deploys only with `wrangler versions upload` followed by `wrangler versions deploy <id>@100%`, and never with `wrangler deploy` or `wrangler triggers deploy`;
  - performs the digest comparison in R31;
  - offers a `workflow_dispatch` input `version_id`, which runs only `wrangler versions deploy <version_id>@100%` and touches neither the site nor gitops.

  A test in the style of `test/weekly-refresh-workflow.test.ts` asserts each point.
- R35. The workflow SHALL NOT edit `.github/workflows/release-please.yml` and SHALL NOT need it edited.

### Static files and documents (issue AC 14, 15, 16)

- R36. WHEN `npm run build` completes THE SYSTEM SHALL produce `dist/llms.txt` with exactly the copy in design.md "Copy", and `dist/` SHALL still contain no `.js` file.
- R37. THE SYSTEM SHALL add `src/content/adr/0007-public-mcp-on-a-worker.md`: Nygard form, bilingual, `visibility: public`. It records:
  - the decision;
  - the alternatives (a service in the cluster; an njs handler inside nginx);
  - the token and route model;
  - the rate-limit caveat: approximate and counted per Cloudflare location, an abuse brake rather than a strict global quota;
  - the Workers Free limits the design relies on (100,000 requests per day, 10 ms CPU per invocation);
  - revisit criteria.
- R38. THE SYSTEM SHALL add `docs/mcp-worker.md` documenting deploy, the post-deploy digest check, rollback, and the same rate-limit caveat.
- R39. THE SYSTEM SHALL add this cycle's journal entry with `status: in_progress` and `issue_opened_at: '2026-12-06T23:11:18Z'`.

## Out of scope

Copied from the issue:

- Any tool that writes, sends a message or accepts contact details.
- OAuth, API keys, sessions, SSE, subscriptions, resources, prompts, MCP Apps.
- The 2026-07-28 protocol era. This cycle serves the `initialize` handshake (2025-11-25 and older) only; the second era follows Academy's `mcp-protocol.mjs` in its own cycle.
- `mctl.ai/mcp` (different repository; decided after this endpoint is live).
- Server Cards / `.well-known` discovery (mctlhq/.github#410).
- Journal entries and ADR bodies as MCP tools.
- Any change to `nginx.conf` routing, the image, or the CSP.
- Analytics or request logging of tool arguments.

Added by this proposal:

- Editing `.github/workflows/release-please.yml`, `.github/workflows/claude-review.yml` or `.github/dependabot.yml` (human-reserved).
- Creating the Worker, attaching routes, minting the token, creating the `cloudflare-production` environment (owner prerequisites 2-4 of the issue).
- Per-repository commit and release counts in `portfolio_metrics` (`per_repo` is excluded).

## Open questions

- Owner prerequisites 2-4 (the Worker `portfolio-mcp` exists with the two exact routes; an `Editor` token scoped to that Worker; the environment `cloudflare-production` holding it) could not be observed from this run. Prerequisite 1 is observed: the AGENTS.md exception is present. The cycle should not start until the owner confirms 2-4.
- The `cloudflare-production` environment needs deployment-ref rules that allow both the release tags (pattern `*.*.*`, used by the release trigger) and `main` (used by the manual rollback dispatch). This is an owner setting, so it is listed in the runbook and not implemented.
- `workers_dev = false` and `preview_urls = false` are applied by `wrangler deploy` and `wrangler triggers deploy`, which the CI path deliberately never runs because they touch triggers. The owner applies them once at bootstrap, with an owner credential or in the dashboard. The CI test only proves the committed configuration says so. The reviewer step "no reachable workers.dev or version URL" is what proves the live state.
- Whether the SDK's unknown-tool answer is a JSON-RPC error or an `isError` result depends on the pinned SDK version. R20 accepts either, as long as it is never a success; the test pins the behaviour of the pinned version.
- ADR-0007 and journal prose (beyond the journal title given in design.md) are not supplied by the issue. The implementer writes them from the facts listed in R37 and design.md, as in previous cycles. The reviewer should read the Russian half.
- `wrangler` as a root devDependency also installs `workerd` into the Docker builder stage's `npm ci`. That costs build time but does not change the image (only `dist/` is copied). If that cost is unwanted, a separate `worker/package.json` would need a Dependabot entry, and `.github/dependabot.yml` is human-reserved.
