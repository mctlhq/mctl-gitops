# Design: issue-237-q27-the-mcp-worker-fits-the-10-ms-cpu-bu

## Current state

Request path (read in the clone at `main`, package version 0.1.63):

- `worker/index.mjs` `createHandler({ catalogJson, contentDigest })` runs the
  guards in order: host and path (404 `not_found`), method (405
  `method_not_allowed`, `Allow: POST`), `authorization`/`cookie` (400
  `credentials_not_accepted`), foreign Origin (403 `origin_not_allowed`), rate
  limit keyed by `cf-connecting-ip ?? 'unknown'` (429 `rate_limited`),
  declared and streamed body size via `readBounded` from `worker/guards.mjs`
  (413 `request_too_large`), `JSON.parse` (400 `invalid_json`). It then parses
  the catalog once (`catalog ??= JSON.parse(catalogJson)`) and, on every
  request, constructs `new McpServer(...)` with
  `new CfWorkerJsonSchemaValidator()`, calls `registerPortfolioTools`, builds a
  `WebStandardStreamableHTTPServerTransport({ enableJsonResponse: true })`,
  connects, handles and closes. Every response goes through `stripState`
  (drops `set-cookie`, `mcp-session-id`).
- `worker/tools.mjs` imports `zod`, exports `SERVER_NAME`, `INSTRUCTIONS`,
  `DESCRIPTIONS`, and `registerPortfolioTools(server, catalog, digest)` which
  registers four tools with zod `inputSchema` (`.strict()`) and `outputSchema`.
  The handlers are pure functions of the parsed catalog.
- `worker/result.mjs` exports `READ_ONLY`, `ok(payload)`, `typedError(code)`.
- `scripts/build-mcp-catalog.mjs` writes `public/mcp-catalog.json` and
  `worker/generated/catalog.mjs` (`CATALOG_JSON`, `CONTENT_DIGEST`), both
  gitignored (`.gitignore`: `/worker/generated/`).
- `worker/wrangler.json`: `main: index.mjs`, one `MCP_RATE_LIMITER` binding,
  60 per 60 s.
- `package.json`: `@modelcontextprotocol/sdk` 1.32.2, `zod` 4.6.7 and
  `@cfworker/json-schema` 4.1.8 are already `devDependencies` (wrangler bundles
  them); the only runtime dependency is `astro`. No change is needed there.

SDK 1.32.2 behaviour the dispatcher must reproduce (read from the published
tarball, `dist/esm`):

- `server/webStandardStreamableHttp.js` `handlePostRequest`: Accept must
  contain both `application/json` and `text/event-stream`, else 406 JSON-RPC
  -32000; Content-Type must parse as `application/json`, else 415 -32000;
  arrays over `MAX_BATCH_SIZE` (100) are 400 -32600; a message failing
  `JSONRPCMessageSchema` is 400 -32700 "Parse error: Invalid JSON-RPC
  message"; `initialize` in a batch of more than one is 400 -32600; a
  non-initialize request whose `mcp-protocol-version` header is not in
  `SUPPORTED_PROTOCOL_VERSIONS` is 400 -32000; a body with only notifications
  or responses is 202 with no body; otherwise 200 `application/json`, one
  object for one request or an array for several.
- `types.js`: `LATEST_PROTOCOL_VERSION = '2025-11-25'`,
  `SUPPORTED_PROTOCOL_VERSIONS = ['2025-11-25','2025-06-18','2025-03-26','2024-11-05','2024-10-07']`.
- `server/index.js` `_oninitialize`: echoes a supported requested version,
  else `LATEST_PROTOCOL_VERSION`; result key order `protocolVersion`,
  `capabilities`, `serverInfo`, `instructions`. `ping` returns `{}`.
- `server/mcp.js`: capabilities `{ tools: { listChanged: true } }`; unknown
  tool or invalid arguments become a tool result
  `{ content: [{ type: 'text', text: 'MCP error -32602: ...' }], isError: true }`;
  an unknown method is JSON-RPC -32601 "Method not found".
- `shared/protocol.js`: success envelope key order is `result`, `jsonrpc`,
  `id`; error envelope is `jsonrpc`, `id`, `error`.

Tests (`test/mcp-*.test.ts`, `test/support/mcp.ts`): `makeHandler(root)` builds
the catalog and calls `createHandler`; `post()` sends no `cf-connecting-ip`;
`mcp-client.test.ts` drives the SDK client through a fetch shim that calls
`handler.fetch(req, env())` without that header either.
`mcp-worker-config.test.ts` asserts the `CfWorkerJsonSchemaValidator` import
and that the only `fetch(` line under `worker/` (excluding `generated/`) is
`index.mjs: async fetch(request, env) {`. `.github/workflows/mcp-worker.yml`
runs `node --test test/mcp-*.test.ts` before upload, so every new
`test/mcp-*` test also runs at deploy time. `build.yml` runs
`npx wrangler deploy --dry-run --config worker/wrangler.json --outdir "$RUNNER_TEMP/worker-bundle"`.

ADR-0007 (`src/content/adr/0007-public-mcp-on-a-worker.md`) is bilingual
(`.l.en` / `.l.ru` divs) with the fixed section order Context, Decision,
Consequences, Drivers, Revisit criteria enforced by `test/adr.test.ts`; the
10 ms reliance sentence is in Consequences.

Deployed state checked:

- `$MCTL_GITOPS_ROOT/services/labs/portfolio/values.yaml`: the site runs image
  tag `0.1.63` in tenant `labs`. The Worker is not part of gitops.
- The Worker `portfolio-mcp` itself (versions, routes, CPU analytics) could
  not be observed from this run: there is no Cloudflare access here. The
  baseline numbers (version `8724efa5`, P90 10.6 ms, P99 19.8 ms, 942.87 KiB)
  are taken from the issue, not observed. Recorded under Open questions in
  requirements.md (GraphQL dimension name).
- mctl MCP tools were not called: the site's deployment is not changed by this
  proposal and the gitops file answered the only deployment question.

## Proposed solution

### 1. Build time: record the protocol surface with the real SDK

Move the zod schemas out of the request path into a build-only module,
`scripts/mcp-tool-schemas.mjs`. It imports `zod` and, from `worker/tools.mjs`,
`DESCRIPTIONS`; it exports `registerToolDefinitions(server)` which calls
`server.registerTool(name, { description, inputSchema, outputSchema, annotations: READ_ONLY }, handler)`
with exactly the schemas `worker/tools.mjs` has today (moved verbatim, not
rewritten) and a placeholder handler.

`scripts/build-mcp-catalog.mjs` gains `buildProtocol()` which, in Node at build
time, constructs `new McpServer({ name: SERVER_NAME, version: '0.0.0' }, { instructions: INSTRUCTIONS })`,
calls `registerToolDefinitions`, connects an `InMemoryTransport` pair (or the
web-standard transport with `enableJsonResponse`) and sends one `tools/list`
and one `initialize`. From the replies it emits a third generated file,
`worker/generated/protocol.mjs`:

- `TOOLS_LIST_RESULT` — the exact `JSON.stringify` text of the `tools/list`
  `result` (a string, never parsed at runtime);
- `INIT_CAPABILITIES` — the `JSON.stringify` text of `capabilities`;
- `SERVER_NAME`, `INSTRUCTIONS` as captured;
- `SUPPORTED_PROTOCOL_VERSIONS`, `LATEST_PROTOCOL_VERSION` copied from
  `@modelcontextprotocol/sdk/types.js`;
- `TOOL_NAMES` in registration order.

Because the strings are produced by the SDK that 0.1.63 ran, byte identity
with 0.1.63 holds by construction, and a future SDK or zod upgrade that changes
them is caught by the R3 fixture test rather than shipped silently. The CLI
writes `protocol.mjs` next to `catalog.mjs`, honouring `--worker-dir`;
generation stays deterministic (no timestamps). `buildCatalog` and
`workerModule` keep their current signatures and outputs, so
`mcp-catalog-bytes.test.ts` and `mcp-catalog.test.ts` are unaffected.

### 2. Request time: a small dispatcher

New `worker/dispatch.mjs` (plain JS, no imports beyond `./tools.mjs`,
`./result.mjs`, `./generated/protocol.mjs`):

- `checkTransport(request)` — Accept and Content-Type rules as in SDK 1.32.2
  (406 / 415, JSON-RPC -32000).
- `validateMessages(parsedBody)` — single object or array (max 100); each item
  must be a JSON-RPC 2.0 request (`id` string or number, `method` string,
  optional object `params`), notification, result response or error response;
  otherwise 400 -32700. Batch containing `initialize` with other messages: 400
  -32600.
- Protocol header: for any non-`initialize` batch, an `mcp-protocol-version`
  header outside `SUPPORTED_PROTOCOL_VERSIONS` is 400 -32000 with the SDK's
  message text.
- No requests in the batch: 202, empty body.
- Per request, by method:
  - `initialize`: result text built by concatenation, key order as the SDK:
    `{"protocolVersion":<negotiated>,"capabilities":INIT_CAPABILITIES,"serverInfo":{"name":<SERVER_NAME>,"version":<catalog.release>},"instructions":<INSTRUCTIONS>}`.
  - `tools/list`: `TOOLS_LIST_RESULT` spliced in as-is.
  - `tools/call`: look up the tool in a plain object map; unknown name, or
    arguments failing the hand-written validator, yield the SDK's tool-error
    shape `{ content: [{ type: 'text', text: 'MCP error -32602: ...' }], isError: true }`
    (texts `Tool <name> not found` and `Input validation error: Invalid arguments for tool <name>: ...`);
    otherwise the tool function's result.
  - `ping`: `{}`.
  - anything else: JSON-RPC error -32601 `Method not found`.
- Envelope text `{"result":<r>,"jsonrpc":"2.0","id":<id>}` /
  `{"jsonrpc":"2.0","id":<id>,"error":{...}}`; one response is an object,
  several an array; status 200, `Content-Type: application/json`.

The exact error code for each malformed-message case is aligned against the
0.1.63 handler by the parity test (T3), which is the oracle; where this design
and the baseline disagree, the baseline wins.

`worker/tools.mjs` is rewritten without zod: it keeps `SERVER_NAME`,
`INSTRUCTIONS`, `DESCRIPTIONS` byte-for-byte (the build module and
`test/mcp-tools.test.ts` read them), and exports `TOOLS`, a map from tool name
to `{ validate(args) -> string | null, run(args, catalog, digest) -> result }`.
`run` bodies are the current handler bodies unchanged (`pick`, `summarise`,
`ok`, `typedError`). Validators are hand-written for the four inputs:
arguments absent or a plain object; no keys beyond the declared ones
(`.strict()`); `lang` absent or `'en'|'ru'`; `group` absent or
`'platform'|'product'`; `slug` a string of length at most 64 matching
`^[a-z0-9-]+$`. Runtime output-schema validation is dropped: outputs are pure
functions of a catalog the build already validates, and T2 validates every
possible result against the declared `outputSchema` in CI and at deploy time.

`worker/result.mjs` stays as is (still no imports).

`worker/index.mjs` keeps `createHandler({ catalogJson, contentDigest })` and
the default export. Guard order becomes: host and path, method, credentials,
Origin, **client address** (new: missing or empty `cf-connecting-ip` -> 400
`client_address_required` via `reject`), rate limit keyed by the address
(the `'unknown'` fallback is removed), declared and streamed size, JSON parse,
then `dispatch`. The catalog is parsed lazily once per handler instance
(unchanged `catalog ??= JSON.parse(catalogJson)`), only for `initialize` and
`tools/call`. `stripState` stays on every response. Nothing in `worker/`
imports zod, the SDK or `@cfworker/json-schema`, so wrangler's bundle shrinks
to the four source files plus the generated catalog and protocol modules.

### 3. Tests

- `test/support/mcp.ts`: `makeHandler(root)` returns `handler` whose `fetch`
  adds `cf-connecting-ip: 192.0.2.1` (TEST-NET-1) when the request has none,
  mirroring the Cloudflare edge which always sets it; it also returns
  `rawHandler` (the unwrapped `createHandler` result) for R7 tests. The
  wrapper rebuilds the request with `new Request(req, { headers, duplex: 'half' })`
  so streamed bodies survive. An explicit header is never overwritten, so
  `mcp-ratelimit.test.ts` still sees `203.0.113.9`. No assertion in any
  existing test file changes.
- `test/support/mcp-baseline-0.1.63/`: a verbatim copy of `worker/index.mjs`,
  `worker/tools.mjs`, `worker/result.mjs` and `worker/guards.mjs` at 0.1.63,
  with the one import path changed to `../../../worker/generated/catalog.mjs`
  and a header comment saying it is the frozen reference for parity and
  cold-start tests and must not be edited. It runs on the devDependencies SDK
  and zod. It is outside `worker/`, so it never enters the bundle and does not
  trip the `fetch(` scan in `mcp-worker-config.test.ts`.
- `test/fixtures/mcp-0.1.63/initialize.json` and `tools-list.json`: the
  `result` members as returned by the baseline for the INIT request of
  `test/support/mcp.ts`, written with `JSON.stringify(result)` (no
  pretty-printing). Recorded once by `scripts/record-mcp-fixtures.mjs`, which
  runs the baseline copy; the script is committed so the recording is
  reproducible.
- New tests are listed in tasks.md (T1 to T7).

Cold-start harness (`test/support/mcp-cold.mjs`, run as a child process):
argument 1 is the module path (new `worker/index.mjs` or the baseline
`index.mjs`), argument 2 the method. Before measuring it constructs the
`Request` it will send and one throwaway `Response`, because in workerd these
are runtime built-ins and Node's lazy undici load must not be charged to
either handler. Then `c0 = process.cpuUsage()`, `await import(module)`,
`c1`, `await mod.default.fetch(request, env)`, `await res.text()`, `c2`, and
prints `{ importUs, requestUs }` (user + system) as JSON. The test spawns five
processes per (handler, method), takes medians and asserts
`median(new) * 3 <= median(baseline)` per method; it reports all numbers with
`t.diagnostic` so the ADR numbers can be copied from a run.

### 4. Bundle size step

`scripts/check-worker-bundle.mjs <outdir> [--max 153600]` finds the bundled
entry wrangler wrote (`index.js`, falling back to the single `.js`/`.mjs` file
in the directory), prints its size in bytes and KiB, and exits 1 if it exceeds
the limit or if it contains `node_modules/@modelcontextprotocol/` or
`node_modules/zod/` (the module path comments esbuild leaves in wrangler's
unminified output; a cheap guard that the SDK stayed off the path). In
`build.yml`, a new step "Worker bundle is at most 150 KiB" runs it right after
"Worker bundles offline" with the same `$RUNNER_TEMP/worker-bundle`.
`test/check-worker-bundle.test.ts` (not `mcp-*`, so it does not run at deploy
time) unit-tests the script on synthetic directories and asserts the step is
present in `build.yml` after the dry run.

### 5. Documentation

ADR-0007, Consequences section, appended after the paragraph "The design
relies on the Workers Free limits..." in each language. Slots in angle
brackets are filled by the implementer from its own run (see requirements.md
Open questions); everything else is verbatim.

EN:

> Measured on 2026-12-07 for release 0.1.63 (Worker version `8724efa5`, 91 requests, no errors), CPU time per invocation was P50 2.9 ms, P75 3.4 ms, P90 10.6 ms and P99 19.8 ms: about one request in ten was over the limit. A warm request cost 0.5 to 0.75 ms; the first request in a fresh process cost 31 to 35 ms whatever the method, because the handler built the MCP SDK server, a JSON Schema validator, a transport and four zod-described tools on every request and converted the schemas to JSON Schema for `tools/list`. The bundle was 942.87 KiB.
>
> Issue #237 moved that work to build time. The SDK, run once by `scripts/build-mcp-catalog.mjs`, records the `initialize` and `tools/list` results, and a small dispatcher answers requests without the SDK or zod. The bundle is now <BUNDLE> KiB. In the cold-start test, one request in a fresh process costs <NEW> ms against <OLD> ms for the 0.1.63 handler, measured in the same run on <MACHINE>.
>
> The rule that follows: the Worker's request path carries no dependency whose cold cost has not been measured. Adding one needs a cold-start measurement in `test/mcp-cold-start.test.ts` first.

RU:

> 7 декабря 2026 года для релиза 0.1.63 (версия Worker'а `8724efa5`, 91 запрос, без ошибок) процессорное время на вызов составило P50 2,9 мс, P75 3,4 мс, P90 10,6 мс и P99 19,8 мс: примерно каждый десятый запрос выходил за лимит. Тёплый запрос стоил от 0,5 до 0,75 мс; первый запрос в новом процессе — от 31 до 35 мс при любом методе, потому что обработчик на каждый запрос создавал сервер MCP SDK, валидатор JSON Schema, транспорт и четыре инструмента со схемами zod и переводил эти схемы в JSON Schema для `tools/list`. Бандл весил 942,87 КиБ.
>
> Issue #237 перенёс эту работу на этап сборки. SDK один раз запускается в `scripts/build-mcp-catalog.mjs` и записывает результаты `initialize` и `tools/list`, а запросы обслуживает небольшой диспетчер без SDK и zod. Бандл теперь весит <BUNDLE> КиБ. В тесте холодного старта один запрос в новом процессе стоит <NEW> мс против <OLD> мс у обработчика 0.1.63, измерено в одном прогоне на <MACHINE>.
>
> Правило, которое из этого следует: на пути запроса Worker'а нет зависимостей, чья стоимость холодного старта не измерена. Чтобы добавить такую зависимость, сначала нужно измерение холодного старта в `test/mcp-cold-start.test.ts`.

Number formatting follows each language: a decimal point in EN, a decimal
comma in RU, the same digits. `<MACHINE>` is a short hardware description in
each language (e.g. "an x64 CI runner" / "x64-раннере CI").

`docs/mcp-worker.md`, new section after "Rate limit caveat" (English only, as
the rest of the file):

````markdown
## Reading CPU time after a deploy

The Workers Free plan allows 10 ms of CPU per invocation (ADR-0007). After a
release, send traffic for at least ten minutes, then read CPU time for the new
version from the Cloudflare GraphQL Analytics API
(`https://api.cloudflare.com/client/v4/graphql`) with a token that has
`Account Analytics: Read`. The version id is the one the upload step printed.

```graphql
query WorkerCpu($accountTag: string!, $version: string!, $since: Time!, $until: Time!) {
  viewer {
    accounts(filter: { accountTag: $accountTag }) {
      workersInvocationsAdaptive(
        limit: 10
        filter: {
          scriptName: "portfolio-mcp"
          scriptVersion: $version
          datetime_geq: $since
          datetime_leq: $until
        }
      ) {
        dimensions { scriptVersion }
        sum { requests errors }
        quantiles { cpuTimeP50 cpuTimeP90 cpuTimeP99 }
      }
    }
  }
}
```

`cpuTimeP*` are in microseconds: 10 ms is 10000. The goal is met when
`cpuTimeP99` stays under 10000 over at least 200 requests. A cold isolate is
the expensive case, so spread the requests out rather than sending them in one
burst.
````

Journal entry `src/content/journal/<date>-q27-mcp-worker-cpu-budget.md`, same
frontmatter shape as `2026-12-07-q26-public-read-only-mcp-endpoint.md`
(`service: portfolio`, `issue: https://github.com/mctlhq/portfolio/issues/237`,
`proposal_slug: issue-237-q27-the-mcp-worker-fits-the-10-ms-cpu-bu`,
`status: in_progress`, `visibility: public`, `indexing: noindex`,
`interventions: []`; `pr`, `release` and the post-merge timestamps are filled
by the existing closure flow). Copy:

- title.en: `Q27: The MCP Worker fits the 10 ms CPU budget`
- title.ru: `Q27: MCP Worker укладывается в 10 мс процессорного времени`
- decided.en: `The public MCP endpoint stops building the MCP SDK server and its zod schemas on every request. The SDK now runs once at build time to record the initialize and tools/list results, and a small dispatcher answers requests with the same tools, results, guards and status codes. A cold request costs a fraction of what it did and the Worker bundle shrinks below 150 KiB, so the endpoint stays inside the Workers Free limit of 10 ms of CPU per invocation. A request without a client address is now refused before the rate limiter. The numbers and the rule that no dependency enters the request path unmeasured are recorded in ADR-0007.`
- decided.ru: `Публичный MCP-эндпоинт больше не создаёт сервер MCP SDK и его схемы zod на каждый запрос. SDK теперь один раз запускается при сборке и записывает результаты initialize и tools/list, а запросы обслуживает небольшой диспетчер с теми же инструментами, результатами, проверками и кодами ответа. Холодный запрос стоит в разы меньше, чем раньше, а бандл Worker'а меньше 150 КиБ, поэтому эндпоинт укладывается в лимит Workers Free — 10 мс процессорного времени на вызов. Запрос без адреса клиента теперь отклоняется до ограничителя частоты. Цифры и правило, что ни одна зависимость не попадает на путь запроса без измерения, записаны в ADR-0007.`

If the journal schema requires fields not shown above, the implementer copies
them from the q26 entry's shape, with `issue_opened_at` from the issue.

## Alternatives

1. Keep the SDK, hoist construction to module scope (build `McpServer` and
   the converted schemas once per isolate). Warm requests get cheaper, but the
   observed cost is the cold path: the first request in an isolate still pays
   SDK and zod module evaluation plus the conversion, and the endpoint's low
   traffic means most requests are first requests. The 942 KiB bundle stays.
   Dropped: does not move P90/P99.
2. Keep the SDK transport but serve `tools/list` from a build-time string via
   a raw request handler. Removes the conversion, but the SDK and zod still
   load (the transport validates every message with zod schemas), so the cold
   import and the bundle stay large and criterion 5 fails.
3. Hand-write the JSON Schemas in `worker/` instead of recording them from
   the SDK at build time. Simpler build, but byte identity with 0.1.63 (key
   order, `$schema`, `additionalProperties`, enum shape) would depend on
   transcribing zod's converter output by hand and drift on any edit.
   Recording from the same SDK keeps identity by construction and the fixture
   test still guards upgrades.

## Platform impact

- No migration and no infrastructure change: same Worker name, routes, rate
  limit binding, deploy workflow and token. `package.json` is unchanged (the
  SDK, zod and `@cfworker/json-schema` are already devDependencies and stay,
  for the build script and the tests).
- Backward compatibility: `initialize`, `tools/list` and all successful tool
  results are byte-identical (R3, R8). Observable differences: the message
  text of input-validation tool errors (code and shape kept), and a request
  without `CF-Connecting-IP` now gets 400 `client_address_required`; on the
  Cloudflare edge that header is always set, so real clients are unaffected.
- Resource impact: bundle from about 943 KiB to well under 150 KiB; cold CPU
  per request to at most a third of today's in the local test.
- Risk: the dispatcher diverges from the SDK on an edge case (malformed
  message, batch). Mitigation: parity test T3 runs the same request set
  through the frozen 0.1.63 handler and the new one and compares status and
  body or error code.
- Risk: the cold-start test is timing-based and also runs at deploy time
  (`node --test test/mcp-*.test.ts` in `mcp-worker.yml`). Mitigation:
  relative comparison in one run, medians of five processes, Request/Response
  warmed outside the window; the expected ratio (31-35 ms against a few ms)
  leaves a wide margin.
- Risk: an SDK upgrade by Dependabot changes the recorded `tools/list`.
  Mitigation: T1 fails against the 0.1.63 fixture; the upgrade then needs an
  explicit decision to re-record.
- Risk: production P99 still above 10 ms because part of the cold cost is
  workerd isolate start outside the handler. Mitigation: the reviewer step
  reads P99 after release; if it is still over, the next cycle has the
  measurement method in `docs/mcp-worker.md` to locate it.
