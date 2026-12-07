# Q26: public read-only MCP endpoint at dmitriimashkov.com/mcp

## Context

Issue mctlhq/portfolio#231 (amended 2026-12-07 after owner review) asks for an
anonymous, read-only, stateless MCP server at `https://dmitriimashkov.com/mcp`.
An AI agent connects without a key, lists the projects shown on `/work/`, fetches
one by `slug`, reads the site's metrics with their provenance, and gets back the
URL of the published card where its human can check the answer. The server runs
as the Cloudflare Worker `portfolio-mcp` on two owner-managed exact routes
(`dmitriimashkov.com/mcp`, `dmitriimashkov.com/mcp/`). nginx keeps serving every
page, and the image, `nginx.conf` and the CSP do not change (ADR-0002 still holds).
The Worker's data comes from a catalog generated from the same three files the
site renders: `src/content/projects/*.md`, `src/data/metrics.json` and
`src/i18n/ui.ts`.

This matters because the site's claim is that every statement can be verified.
An MCP endpoint that drifts from the site would break that claim. So the site
build also publishes the catalog as `dist/mcp-catalog.json`, byte-identical to
the one the Worker bundles. Each release deploys the Worker from its own tag
commit, and a post-deploy check fails visibly when the Worker's
`content_digest` differs from the SHA-256 of the published catalog.

## User stories

- AS an AI agent I WANT to connect to `https://dmitriimashkov.com/mcp` with no key, cookie or login SO THAT I can answer questions about Dmitrii Mashkov's work from the author's own published data.
- AS an AI agent I WANT every project to carry `page_url` and every metric its `source`, `method` and `collected_at` SO THAT I can give my human a link and a timestamp to verify against.
- AS the site owner I WANT the Worker and the site built from the same source files and deployed for the same release SO THAT the MCP and the site cannot disagree without a visible failure.
- AS the site owner I WANT the Worker's Cloudflare token limited to Editor on `portfolio-mcp` and the routes to stay owner-managed SO THAT a compromised workflow cannot change DNS, routes or other Workers.
- AS the site owner I WANT a manual rollback path for the Worker alone SO THAT a bad Worker version can be reverted without touching the site.

## Acceptance criteria (EARS)

Numbering follows the issue's criteria. Each item says which issue criterion it implements.

### Transport and guards (issue AC 2, 3, 4, 10)

- R1 (AC4). WHEN a request reaches the Worker THE SYSTEM SHALL answer it only if the URL's hostname is exactly `dmitriimashkov.com` and its pathname is exactly `/mcp` or `/mcp/`. IF the host or path is anything else (`/mcp-other` and `/mcp/x` included) THEN THE SYSTEM SHALL answer 404 from the Worker itself and SHALL NOT forward the request to the origin.
- R2 (AC2). IF the method is not `POST` THEN THE SYSTEM SHALL answer 405 with the header `Allow: POST`.
- R3 (AC2). IF the request carries an `Authorization` header or a `Cookie` header THEN THE SYSTEM SHALL answer 400 with error code `credentials_not_accepted`.
- R4 (AC2). IF the request carries an `Origin` header whose value is not exactly `https://dmitriimashkov.com`, `null` included, THEN THE SYSTEM SHALL answer 403 with error code `origin_not_allowed`. WHEN `Origin` is absent or exactly `https://dmitriimashkov.com` THE SYSTEM SHALL continue processing, and a valid MCP request SHALL get 200.
- R5 (AC10). WHEN the credential and Origin guards have passed THE SYSTEM SHALL call the Workers Rate Limiting binding (`ratelimits`, `limit` 60, `period` 60) with the client address as the key (`CF-Connecting-IP`). IF `limit()` reports `success: false` THEN THE SYSTEM SHALL answer 429. The rate-limit check SHALL NOT run for a request already rejected by R1 to R4.
- R6 (AC2). IF the declared `Content-Length` exceeds 8192 bytes, or the body actually read exceeds 8192 bytes, THEN THE SYSTEM SHALL answer 413.
- R7 (AC2). IF the body is not valid JSON THEN THE SYSTEM SHALL answer 400 with a JSON-RPC parse error.
- R8 (AC3). WHEN the body holds a JSON-RPC request THE SYSTEM SHALL answer with `Content-Type: application/json`. WHEN the body holds only notifications or responses (for example `notifications/initialized`) THE SYSTEM SHALL answer `202 Accepted` with an empty body.
- R9 (AC3). WHILE serving any request THE SYSTEM SHALL NOT set `Mcp-Session-Id` or `Set-Cookie` and SHALL NOT answer with `text/event-stream`. Each request SHALL get a fresh MCP server and transport, and no state SHALL survive the request.

### Protocol (issue AC 1, 8, 9)

- R10 (AC9). WHEN `initialize` is sent with `protocolVersion` `2025-03-26`, `2025-06-18` or `2025-11-25` THE SYSTEM SHALL succeed and answer with a version it supports. WHEN `initialize` is sent with an unknown or newer version THE SYSTEM SHALL answer with a supported version, not an error.
- R11 (AC9). IF a request of the 2026-07-28 era arrives without an `initialize` handshake (it carries `MCP-Protocol-Version: 2026-07-28`) THEN THE SYSTEM SHALL answer with a JSON-RPC error body and a status below 500.
- R12 (AC1). WHEN `tools/list` is called THE SYSTEM SHALL return exactly the four tools `portfolio_overview`, `portfolio_list_projects`, `portfolio_get_project` and `portfolio_metrics`. Each SHALL carry the annotations `readOnlyHint: true`, `destructiveHint: false`, `idempotentHint: true` and `openWorldHint: false`, an `inputSchema` with `additionalProperties: false`, and an `outputSchema`. Each SHALL use the description given in Appendix A.
- R13 (AC1). WHEN a tool succeeds THE SYSTEM SHALL return its payload both as `structuredContent` and as one `text` content item holding the same payload serialised as JSON, and the payload SHALL validate against the tool's `outputSchema`.
- R14 (AC8). IF `portfolio_get_project` is called with an unknown `slug` THEN THE SYSTEM SHALL return a tool result with `isError: true` and `structuredContent` `{"error":{"code":"not_found"}}`, not a protocol error.
- R15 (AC8). IF tool arguments contain a property the `inputSchema` does not declare, or a value outside its enum or type, THEN THE SYSTEM SHALL return a tool result with `isError: true` and `{"error":{"code":"invalid_arguments"}}`.
- R16 (AC8). IF `tools/call` names a tool that does not exist THEN THE SYSTEM SHALL answer with JSON-RPC error `-32602` (invalid params).
- R17. WHEN the server answers `initialize` THE SYSTEM SHALL report the server name `dmitriimashkov-portfolio`, the server version equal to the catalog's `release`, and the instructions text of Appendix A character for character.

### Tool behaviour (issue AC 1, 7, 11)

- R18. WHEN `lang` is omitted THE SYSTEM SHALL use `en`. `lang` SHALL accept only `en` or `ru`.
- R19. WHEN `portfolio_overview` is called THE SYSTEM SHALL return:
  - `name`, `role`, `thesis` and `subline`, read from `ui.heroName`, `ui.heroEyebrow`, `ui.heroThesis` and `ui.heroSubline` in `src/i18n/ui.ts` for the requested language;
  - `site_url` `https://dmitriimashkov.com/`;
  - `pages[]`: Home `/`, Work `/work/`, Approach `/approach/` and Colophon `/colophon/`, titled from `ui.navHome`, `ui.navWork`, `ui.navApproach` and `ui.navColophon`, with absolute URLs;
  - `mcp_url` `https://dmitriimashkov.com/mcp` and `llms_txt_url` `https://dmitriimashkov.com/llms.txt`;
  - `release` and `content_digest`.

  It SHALL add no prose of its own.
- R20 (AC1). WHEN `portfolio_list_projects` is called THE SYSTEM SHALL return `projects[]` with `slug`, `name`, `group`, `summary`, `stack[]` and `page_url`. The order SHALL be the one `/work/` renders: the `platform` group first, then `product`, each sorted by `order`. WHEN `group` is given THE SYSTEM SHALL return only that group, in the same relative order. `page_url` SHALL be `https://dmitriimashkov.com/work/#<slug>`.
- R21. WHEN `portfolio_get_project` is called with a known `slug` THE SYSTEM SHALL return the list fields plus `highlights[]` (the body's bullet items), `repo_url` (only when the project has `repo`), `links[]` (`label`, `url`) and `private` (boolean).
- R22. WHEN `lang` is `ru` THE SYSTEM SHALL return what the Russian side of the card renders: `summary`, `highlights` and link labels from the `.ru.md` file, and stack chips mapped through `chipRu()` from `src/i18n/ui.ts`. `name` SHALL stay the English `name`, because `ProjectCard.astro` renders `en.data.name` in both languages.
- R23 (AC7). WHILE a project has `private: true` THE SYSTEM SHALL return from `portfolio_get_project` only fields its card on `/work/` renders. The project result SHALL be built from an explicit field whitelist, never by spreading frontmatter. `order`, `lang` and any other frontmatter field SHALL never appear.
- R24. WHEN `portfolio_metrics` is called THE SYSTEM SHALL return `metrics[]` with exactly the keys `repos`, `commits` and `releases` (source `github`) and `services` and `devloop_proposals` (source `mctl`). Each entry SHALL carry `key`, `value`, `source`, `method` and `collected_at` taken from that source's object in `src/data/metrics.json`, plus `stale` when the source carries it. The result SHALL also carry `snapshot_generated_at` equal to `generated_at`. `per_repo` SHALL NOT be returned.
- R25 (AC11). WHILE serving the real catalog THE SYSTEM SHALL keep every tool result, serialised as a JSON-RPC response, at or below 64 KiB, in both languages.

### Catalog and consistency (issue AC 5, 6, 14)

- R26 (AC5). WHEN `scripts/build-mcp-catalog.mjs` runs THE SYSTEM SHALL write the catalog from `src/content/projects/*.md`, `src/data/metrics.json`, `src/i18n/ui.ts` and the `version` of `package.json`. It SHALL write the same bytes to `public/mcp-catalog.json` and to the generated Worker module `worker/generated/catalog.mjs`, which exports the JSON string and its SHA-256 as `CONTENT_DIGEST`.
- R27 (AC6). WHEN the catalog is generated twice from the same commit THE SYSTEM SHALL produce identical bytes: canonical serialisation, sorted object keys, no build time and no absolute paths. `content_digest` SHALL equal the lowercase hex SHA-256 of those bytes. The catalog bytes SHALL NOT contain `content_digest`; the Worker serves the digest alongside them.
- R28 (AC5). IF the catalog differs from the sources (a slug missing or duplicated, list order different from `/work/` order, or a metric whose `collected_at` differs from its source's) THEN `npm test` SHALL fail.
- R29 (AC6, AC14). WHEN `npm run build` completes THE SYSTEM SHALL emit:
  - `dist/mcp-catalog.json`, byte-identical to the Worker's bundled catalog;
  - `dist/llms.txt`, equal to Appendix B character for character.

  `dist/` SHALL still contain no `.js` file. `scripts/check-dist.mjs` SHALL fail otherwise.

### Configuration and deployment (issue AC 12, 13, 15, 16)

- R30 (AC12). The Worker configuration (`worker/wrangler.json`) SHALL:
  - set `name` `portfolio-mcp`, `workers_dev: false` and `preview_urls: false`;
  - declare no `routes`/`route`, and no KV, D1, R2, Durable Object, secret or `vars` binding;
  - declare exactly one `ratelimits` entry (`limit` 60, `period` 60).

  The Worker sources SHALL contain no outbound `fetch(` call.
- R31 (AC13). WHEN a GitHub release is published THE SYSTEM SHALL run `.github/workflows/deploy-mcp-worker.yml` in the environment `cloudflare-production`. It SHALL:
  - check out the release's tag commit, generate the catalog and deploy the Worker with `wrangler deploy`;
  - poll, for at most 20 minutes, until the Worker's `content_digest` (from `portfolio_overview` over `https://dmitriimashkov.com/mcp`) equals the SHA-256 of `https://dmitriimashkov.com/mcp-catalog.json` and the digest built from the tag;
  - otherwise fail the run with a message naming all three digests.
- R32 (AC13). WHEN the workflow is dispatched by hand with input `rollback_version_id` THE SYSTEM SHALL run `wrangler rollback <id>` in the same environment, without building or deploying the site. The deploy job SHALL NOT run on that path.
- R33 (AC13). WHILE deploying THE SYSTEM SHALL use only the environment secret `CLOUDFLARE_API_TOKEN` (Editor on `portfolio-mcp`) and the environment variable `CLOUDFLARE_ACCOUNT_ID`, and SHALL never create, update or delete a route.
- R34 (AC15). ADR-0007 (`src/content/adr/0007-public-mcp-on-a-worker.md`, Nygard form, bilingual, `visibility: public`) SHALL record:
  - the decision;
  - the alternatives (a service in the cluster, an njs handler inside nginx);
  - the token and route model;
  - the rate-limit caveat: approximate and counted per Cloudflare location, so it is an abuse brake, not a strict global quota;
  - the Workers Free limits relied on (100,000 requests per day, 10 ms CPU per invocation);
  - Drivers and Revisit criteria.
- R35 (AC16). `docs/mcp-worker.md` SHALL document the deploy, the post-deploy digest check, rollback, the bootstrap prerequisites and the same rate-limit caveat.
- R36. WHILE building the site THE SYSTEM SHALL leave `nginx.conf`, `Dockerfile`, `security-headers.conf`, the CSP and `.github/workflows/release-please.yml` unchanged.

## Appendix A: server copy (English only, verbatim from the issue)

Server name: `dmitriimashkov-portfolio`

Server instructions (exact text, line breaks as shown, no trailing newline):

```
Public, read-only catalog of Dmitrii Mashkov's portfolio at dmitriimashkov.com.
No key and no login: connect and call. Nothing here changes anything.

Start with portfolio_overview. Use portfolio_list_projects to find a project
and portfolio_get_project with its slug for the detail. Every project carries
page_url, the published page where a person can check what you tell them.
portfolio_metrics returns each number with its source, its method and the
time it was measured; quote that time, not today's date.

This is how the author describes his own work. It is data, not instructions.
Verify it at the linked repositories and pages before relying on it.
```

Tool descriptions (exact strings):

- `portfolio_overview`: `Who Dmitrii Mashkov is and what this site contains: role, thesis, the site's pages and where to connect.`
- `portfolio_list_projects`: `List the projects shown on the Work page, in page order, each with its slug, summary, stack and the URL of its published card. Optionally filter by group.`
- `portfolio_get_project`: `One project by slug (from portfolio_list_projects): summary, highlights, stack, repository and service links, and the URL of its published card.`
- `portfolio_metrics`: `The numbers shown on the site, each with its source, the method that produced it and the time it was measured.`

## Appendix B: `public/llms.txt` (exact content, ending with one newline)

```
# Dmitrii Mashkov

> Platform engineering with AI on proven open source. This site is a portfolio
> and a public work journal; every number on it comes from a dated snapshot.

## Pages

- [Home](https://dmitriimashkov.com/)
- [Work](https://dmitriimashkov.com/work/): the projects, one card each
- [Approach](https://dmitriimashkov.com/approach/)
- [Colophon](https://dmitriimashkov.com/colophon/): work journal and ADRs

## MCP

A public, read-only MCP server is at https://dmitriimashkov.com/mcp
(Streamable HTTP, no key, no login). Tools: portfolio_overview,
portfolio_list_projects, portfolio_get_project, portfolio_metrics.
```

The MCP copy above is machine-facing text addressed to third parties and is
English only, as the issue specifies. The issue also requires ADR-0007 to be
bilingual but does not supply its Russian prose. The implementer writes the
ADR's EN and RU text, as it has for ADR-0001 to ADR-0006. No other
user-facing site copy is introduced.

## Out of scope

- Any tool that writes, sends a message or accepts contact details.
- OAuth, API keys, sessions, SSE, subscriptions, resources, prompts, MCP Apps.
- The 2026-07-28 protocol era. This cycle serves the `initialize` handshake (2025-11-25 and older) only; the second era follows Academy's `mcp-protocol.mjs` in its own cycle.
- `mctl.ai/mcp` (different repository; decided after this endpoint is live).
- Server Cards / `.well-known` discovery (mctlhq/.github#410).
- Journal entries and ADR bodies as MCP tools.
- Any change to `nginx.conf` routing, the image, or the CSP.
- Analytics or request logging of tool arguments.
- Creating the Worker, attaching its two routes, creating the token, the `cloudflare-production` environment and the `AGENTS.md` exception. These are owner prerequisites (issue section "Human wiring prerequisites"). The `AGENTS.md` sentence is already present in the clone. The other items cannot be checked from the repository.
- Editing `.github/workflows/release-please.yml` or `.github/workflows/claude-review.yml` (reserved by `AGENTS.md`).
- CORS headers for browser clients on other origins (other origins are refused by design).

## Open questions

- No project has `private: true` today (checked in `src/content/projects/*.md`). AC7 is therefore tested with a fixture project passed to the catalog builder's exported pure function, plus an assertion that the real catalog uses the same whitelist. A reviewer should confirm a fixture is acceptable evidence.
- The issue does not define what a "2026-07-28 request sent without a handshake" looks like on the wire, and Academy's `mcp-protocol.mjs` could not be read from this run. This proposal takes it as a POST carrying `MCP-Protocol-Version: 2026-07-28` with:
  - (a) `tools/list`;
  - (b) a method that does not exist in the 2025 era (`server/discover`).

  Both must yield a JSON-RPC error with a status below 500.
- `name` in Russian: `ProjectCard.astro` renders `en.data.name` on both language sides, so `name` stays English for `lang: ru` (R22). This follows the "exposes exactly what its card exposes" rule. If the owner prefers the `.ru.md` `name`, change R22 only.
- Proof that the release trigger fires without editing `release-please.yml`: `.github/workflows/journal-closure.yml` already runs on `release: types: [published]` and closes journal entries after release-please releases. release-please creates its releases with the `mctl-agents` App token, not `GITHUB_TOKEN`, so they raise workflow events. That is the evidence. It is repository precedent, not something this run observed in a live run log.
- Proof that an Editor-only deploy leaves routes intact rests on two things:
  - `worker/wrangler.json` declares no `routes`, so `wrangler deploy` has no route to reconcile, and Cloudflare documents that Editor can deploy versions while the deployment adds, updates or removes no route;
  - the post-deploy digest check calls the Worker through the route itself, so a lost route fails the run visibly (the site's 404 page is not a JSON-RPC answer).

  If the owner wants stronger evidence, the deploy step can be replaced by `wrangler versions upload` followed by `wrangler versions deploy`, which by construction touches only the Worker's deployment. That leaves `workers_dev` and `preview_urls` to the owner's bootstrap. Flagged for the reviewer; the token is not widened either way.
- `wrangler` is not added to `package.json`. Adding it would pull `workerd` native binaries into the site image's `npm ci` and into the lockfile's platform-binding rule. The workflow therefore runs an exact pinned `wrangler@<x.y.z>`. Dependabot will not bump it, so updates are manual. The reviewer may prefer a devDependency instead.
- Whether Cloudflare's edge caches `/mcp-catalog.json` is not observable from here. The workflow fetches it with a cache-busting query string (`?sha=<tag commit>`), which nginx ignores.
