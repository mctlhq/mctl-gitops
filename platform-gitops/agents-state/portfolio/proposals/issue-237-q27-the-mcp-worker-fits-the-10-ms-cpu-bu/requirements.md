# Q27: the MCP Worker fits the 10 ms CPU budget on a cold isolate

## Context

The Cloudflare Worker `portfolio-mcp` (`worker/index.mjs`, ADR-0007) serves
`https://dmitriimashkov.com/mcp`. ADR-0007 relies on the Workers Free limit of
10 ms CPU per invocation, but Cloudflare analytics for release 0.1.63 (Worker
version `8724efa5`, 91 requests, 0 errors, 2026-12-07) show CPU time P50
2.9 ms, P75 3.4 ms, P90 10.6 ms, P99 19.8 ms. About one request in ten is over
the limit and could be answered with error 1102. Measured locally, a warm
request costs 0.5 to 0.75 ms, while the first request in a fresh process costs
31 to 35 ms whatever the method: the cost is the cold path. On every request
the handler builds an `McpServer`, a `CfWorkerJsonSchemaValidator`, a
`WebStandardStreamableHTTPServerTransport` and four zod-described tools, and
converts the zod schemas to JSON Schema to answer `tools/list`. The bundle is
942.87 KiB (180.57 KiB gzip).

This proposal moves everything that depends only on the tool definitions to
build time and replaces the SDK on the request path with a small JSON-RPC
dispatcher, so that a cold request costs a fraction of today's. Nothing a
client can observe changes: the same four tools, the same results, the same
guards, the same status codes. One guard is added, from the review of #234:
a request without `CF-Connecting-IP` is refused before the rate limiter instead
of sharing an `unknown` bucket.

## User stories

- AS an AI agent connecting to `dmitriimashkov.com/mcp` I WANT every request,
  the first one in a fresh isolate included, to be answered within the Workers
  Free CPU budget SO THAT I never receive Cloudflare error 1102.
- AS the site owner I WANT the request path to carry only code whose cold cost
  has been measured SO THAT the endpoint stays on the Free plan.
- AS an existing MCP client I WANT `initialize`, `tools/list` and every tool
  result to stay byte-identical SO THAT nothing I cached or validated breaks.
- AS the reviewer I WANT a documented GraphQL query for CPU percentiles per
  Worker version SO THAT I can check the goal after a release.

## Acceptance criteria (EARS)

R1 (issue criterion 1). WHEN `npm test` runs THE SYSTEM SHALL pass every
existing `test/mcp-*.test.ts` with its assertions unchanged, except the one
assertion listed here with its reason: `test/mcp-worker-config.test.ts` test
"index.mjs uses the CfWorker JSON Schema validator" asserts that
`worker/index.mjs` imports and instantiates `CfWorkerJsonSchemaValidator`. The
new request path performs no JSON Schema validation and no SDK import, so this
test is replaced by "the request path imports no SDK, zod or JSON Schema
library" (R6). Setup-only changes in `test/support/mcp.ts` (R7) are not
assertion changes.

R2 (issue criterion 2). WHEN the official SDK client
(`@modelcontextprotocol/sdk` `Client` with `StreamableHTTPClientTransport`)
runs the #231 criterion 1 scenario (connect/initialize, `tools/list`,
`portfolio_list_projects`, `portfolio_get_project`) against the handler THE
SYSTEM SHALL complete it, and every tool result for every slug, both `lang`
values and both `group` values SHALL validate against the `outputSchema` the
server declares in `tools/list`.

R3 (issue criterion 3). WHEN a client sends `initialize` or `tools/list` THE
SYSTEM SHALL return a `result` member whose `JSON.stringify` bytes equal those
of release 0.1.63 apart from `serverInfo.version`, verified against fixtures
recorded from the 0.1.63 handler and committed under
`test/fixtures/mcp-0.1.63/`.

R4 (issue criterion 4). WHEN the cold-start test runs THE SYSTEM SHALL, for
each of `initialize`, `tools/list` and `tools/call portfolio_get_project`,
start a fresh Node process, import the Worker module and send one request,
measuring `process.cpuUsage()` for the import and for the request separately;
the median request cost of the new handler SHALL be at most one third of the
median request cost of the 0.1.63 handler measured in the same run on the same
machine.

R5 (issue criterion 5). WHEN `wrangler deploy --dry-run --outdir <dir>` has run
in `build.yml` THE SYSTEM SHALL fail the job if the bundled Worker script it
wrote is larger than 150 KiB (153600 bytes) uncompressed.

R6 (issue criterion 6). WHILE an isolate serves requests THE SYSTEM SHALL do
no work that depends only on the catalog or the tool definitions after the
first request: no zod-to-JSON-Schema conversion, no JSON Schema compilation,
and at most one `JSON.parse` of the catalog text per handler instance. No file
under `worker/` other than `worker/generated/` SHALL import `zod`,
`@modelcontextprotocol/sdk` or `@cfworker/json-schema`.

R7 (issue criterion 7). IF a request that passed the host/path, method,
credentials and Origin guards carries no `CF-Connecting-IP` header (absent or
empty) THEN THE SYSTEM SHALL answer 400 with body
`{"error":"client_address_required"}`, `content-type: application/json` and
`cache-control: no-store`, and SHALL NOT call `MCP_RATE_LIMITER.limit`.

R8. WHEN a client sends any request the 0.1.63 handler answered THE SYSTEM
SHALL answer with the same HTTP status; for a successful JSON-RPC response
(every `tools/call` of every tool, slug, `lang` and `group`, `ping`) THE
SYSTEM SHALL return a body byte-identical to 0.1.63; for a JSON-RPC error or a
tool error (`isError: true`) it SHALL return the same `error.code` or the same
`isError` shape, where only the human-readable message text of input
validation errors may differ.

R9. WHEN the `mcp-protocol-version` header names a version not in the SDK's
`SUPPORTED_PROTOCOL_VERSIONS` on a non-initialize request THE SYSTEM SHALL
answer 400 with JSON-RPC error code -32000, as 0.1.63 does; WHEN `initialize`
requests an unsupported version THE SYSTEM SHALL negotiate to
`LATEST_PROTOCOL_VERSION`.

R10 (issue criterion 8). WHEN ADR-0007 is read THE SYSTEM SHALL show, in both
languages, the 0.1.63 baseline, the new locally measured numbers and the rule
"the Worker's request path carries no dependency whose cold cost has not been
measured".

R11 (issue criterion 9). WHEN `docs/mcp-worker.md` is read THE SYSTEM SHALL
contain a section with a GraphQL query against `workersInvocationsAdaptive`
that reads `cpuTimeP50`, `cpuTimeP90` and `cpuTimeP99` for one Worker version,
with the instruction for running it after a deploy.

R12. WHEN this cycle closes THE SYSTEM SHALL carry a journal entry
`src/content/journal/<date>-q27-mcp-worker-cpu-budget.md` for issue #237.

## Out of scope

- New tools, resources, prompts, discovery files, `llms-full.txt`, a "how to
  connect" page, and any change to the Origin rule.
- Any change to the catalog's content, to `public/llms.txt`, or to the tool
  descriptions and instructions.
- The deploy workflow `.github/workflows/mcp-worker.yml`, the token, the routes
  and the rate-limit numbers (`worker/wrangler.json` `ratelimits`).
- A paid Workers plan.
- `mctl.ai/mcp`.
- Production CPU percentiles (P99 under 10 ms after 200+ requests) and a
  stock-client run against production: these are human reviewer steps after
  the release, not acceptance criteria.

## Open questions

- The ADR copy (design.md) has three numeric slots that can only be filled
  after implementation: the new bundle size and the median cold request cost
  of the new and the 0.1.63 handler. The implementer fills them from the
  output of `scripts/check-worker-bundle.mjs` and the diagnostics of
  `test/mcp-cold-start.test.ts` on its own machine, and states the machine
  class in the same sentence. If the reviewer wants production numbers in the
  ADR instead, that is a follow-up edit after the reviewer step.
- The exact text of input-validation error messages (e.g. a wrong `lang`)
  came from zod in 0.1.63 and cannot be reproduced without zod. R8 keeps the
  code and the `isError` shape and lets the message differ. If the owner
  considers that message part of the contract, it has to be recorded as an
  accepted change.
- The GraphQL dimension name used to filter by Worker version
  (`scriptVersion`) is taken from Cloudflare's public schema and was not run
  against the account here; the implementer has no Cloudflare access either.
  The reviewer confirms it on first use.
