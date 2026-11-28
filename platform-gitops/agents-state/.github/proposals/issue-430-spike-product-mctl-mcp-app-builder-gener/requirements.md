# MCTL MCP App Builder: spike report, synthetic reference model and gated pilot design (mctlhq/.github#430)

## Context

Issue mctlhq/.github#430 (parent #427 commercialization, first-SKU comparison in #428) asks whether MCTL should offer an
"App Builder". A developer would point it at an existing headless MCP server and describe a task in plain words, for
example "Show open tasks with a filter by assignee". The Builder would return a working interactive UI over that
server's tools, delivered as an exported MCP App bundle (variant A), a hosted overlay (B), an A2UI document (C), or a
deterministic schema-to-form baseline compared with agent-assisted design (D). The 2026-11-28 refinement makes the
first functional milestone a web path: "BYO MCP -> Prompt -> Live Dashboard". On that path a developer signs in to
MCTL, enters a remote MCP URL, completes delegated OAuth, generates a validated persistent UI definition, checks it
against the source, and the next day reopens, filters and refreshes it with zero Builder-side model calls.

On 2026-11-28 the owner approved exactly one Investigator run. No implementer, live OAuth, external calls, pilot,
deployment, publication, new service or spend is approved. This proposal therefore delivers research artifacts in
`mctlhq/.github`, following the repository's spike conventions (`docs/spikes/<name>.md`, an offline stdlib
reference model in `docs/spikes/<name>/`, and `roadmap/spikes/<name>.yaml`). The artifacts are: a code-grounded trace
of that prompt through current MCTL code, a typed UI-definition semantics model run against a controlled synthetic
fixture, the protocol for a blind closed pilot with its metrics, a cost estimate, and a GO/REVISE/DEFER
recommendation for the next approval. It matters because the trace shows that a generic remote-MCP client, an
MCTL-account-scoped UI store and a web renderer do not exist today (see design.md, Current state). Without this
evidence, a pilot GO would be approving those missing parts by accident.

## User stories

- AS the owner I WANT a file:line, SHA-pinned trace of "Show open tasks with a filter by assignee" from remote URL to
  next-day reopen, with every step labelled code-confirmed, test-confirmed, reuse candidate or missing, SO THAT I can
  approve or refuse a fixture and pilot knowing what would actually have to be built.
- AS the owner I WANT the semantics of a persisted screen definition shown side by side with a synthetic tool schema
  and response (open-task predicate, row mapping, assignee field, pagination, refresh, source and tool identity,
  schema version, typed bindings, authorization revalidation) before any format comparison, SO THAT the choice
  between A2UI, an MCP Apps HTML bundle and a custom JSON document rests on semantics, not on taste.
- AS a security reviewer I WANT every trust boundary and fail-closed rule listed: tool descriptions and annotations
  as untrusted input, SSRF/DNS rebinding, no upstream token in the iframe, model or bundle, revocation, schema drift,
  cross-account reads. SO THAT no later phase assumes a control that does not exist.
- AS a product owner I WANT separate synthetic-fixture and blind-pilot protocols with defined metrics (Time to First
  Useful App, Semantic Accuracy, Cost per Useful App, Next-Day Return) and separate effort and cost estimates, SO THAT
  feasibility evidence is never presented as market validation.
- AS a reviewer I WANT an offline, deterministic reference model with tests in CI, SO THAT the binding and
  fail-closed claims are checked against something that runs, not just prose.

## Acceptance criteria (EARS)

- WHEN the spike report `docs/spikes/mcp-app-builder.md` is merged THE SYSTEM SHALL contain a trace table for the prompt
  "Show open tasks with a filter by assignee" covering the steps sign-in, URL submission, egress check, discovery, OAuth, tool and
  schema discovery, generation, validation, persistence, render, verification against source, next-day reopen, filter, refresh,
  revocation and schema drift, where each row cites a repository, a pinned commit SHA and a file:line, or says `missing`.
- WHEN a trace row is written THE SYSTEM SHALL label it exactly one of `code-confirmed`, `test-confirmed`, `reuse candidate` or
  `missing`, and SHALL NOT label a capability `code-confirmed` that was only read in documentation.
- WHEN the report states a deployed fact (service, host, flag, image tag, auth mode) THE SYSTEM SHALL name the gitops path or
  read-only mctl tool call it came from, and an unobserved fact SHALL be recorded as unobserved, never as absent.
- WHEN the reference model `docs/spikes/mcp-app-builder/model.py` is given the synthetic fixture tool list, the synthetic
  `list_tasks` response pages and the intent "open tasks, filter by assignee" THE SYSTEM SHALL produce a screen definition whose
  rows, open-task count and per-assignee filter results equal `fixtures/oracle.json` exactly.
- WHEN a binding names a field that is absent from the tool's declared `outputSchema`, or the tool declares no `outputSchema`
  THE SYSTEM SHALL reject that binding with a named reason and SHALL NOT infer a field from a sample response or a description.
- IF the intent's notion of "open" cannot be mapped to a declared enum value or boolean without guessing THEN THE SYSTEM SHALL
  return an `ambiguous` result that lists the candidate fields and values, and SHALL NOT persist a definition.
- WHEN a persisted definition is reopened, filtered or refreshed in the model THE SYSTEM SHALL perform zero model invocations,
  SHALL re-run only the bound read tool calls recorded in the definition, and SHALL emit a trace record per call with a
  correlation id and a `model_calls` counter equal to 0, failures included.
- WHILE a definition is being refreshed THE SYSTEM SHALL revalidate authorization (grant present, not revoked, same principal
  and source identity) before every bound tool call, and IF the grant is revoked or expired THEN THE SYSTEM SHALL stop with
  `reauth_required` and render no stale data as current.
- IF the source tool's input or output schema hash differs from the hash pinned in the definition THEN THE SYSTEM SHALL mark the
  definition `schema_drift`, refuse the refresh, and SHALL NOT re-generate silently.
- IF a tool output violates its declared `outputSchema`, exceeds the size or page bound, or contains markup THEN THE SYSTEM SHALL
  reject or text-escape it, and SHALL never pass it to a renderer as executable HTML or script.
- IF a definition binds a tool that is not on the source's explicit read allowlist (whatever its `readOnlyHint` annotation says)
  THEN THE SYSTEM SHALL reject the definition at validation time.
- IF a principal attempts to load, refresh or enumerate a definition owned by another principal, or two sources expose the same
  tool name THEN THE SYSTEM SHALL refuse the cross-account access and keep tool identity namespaced as (source id, tool name).
- WHEN a source URL is validated in the model THE SYSTEM SHALL refuse non-https URLs, private, loopback, link-local and
  metadata addresses, redirects for MCP calls, and a resolution change between check and connect (DNS rebinding).
- WHEN the pilot protocol section is written THE SYSTEM SHALL define the controlled synthetic fixture and the blind closed pilot
  as separate procedures, with metrics: Time to First Useful App (ends on user confirmation against the source), Semantic
  Accuracy (expected/actual and manual corrections), Cost per Useful App (failed attempts, regenerations and runtime included),
  Next-Day Return (technical reopen distinct from voluntary return for a real task).
- WHEN the report gives a recommendation THE SYSTEM SHALL give exactly one of GO, REVISE or DEFER for the next approval, together
  with the approval scope, stop conditions and separate effort and cost estimates for fixture and pilot. It SHALL keep the product
  verdict (EXPORT_FIRST, HOSTED_OVERLAY, REUSE_EXISTING, WORKSPACE_ONLY, DEFER) as `proposed`, not decided.
- WHEN `roadmap/spikes/mcp-app-builder.yaml` is added THE SYSTEM SHALL pass `roadmap/scripts/validate.py` with lifecycle `proposed`,
  the issue reference mctlhq/.github#430 and the five product outcomes.
- WHILE this proposal is implemented THE SYSTEM SHALL make no network call, OAuth flow, MCP connection, model call or payment, and
  SHALL use synthetic data only. The Libertex and OpenProject contracts may be described at schema level only.

## Out of scope

- Any live connection, OAuth, tool call or data retrieval against any MCP server. That includes projects.mctl.ai,
  argocd.mctl.ai, tg.mctl.ai, https://mcp-beta.libertex.org/mcp and OpenProject (#431).
- Building the Builder, a new service, a new gateway, a new token store, a web renderer, an export pipeline, a hosted
  overlay, or any change to mctl-telegram, mctl-api, mctl-web or mctl-portal.
- Running the synthetic fixture on real MCP Apps hosts, running the closed pilot, interviews, outreach, pricing tests,
  Creem/seller-access work (#1197) or publication. Each needs a separate owner GO.
- Write tools, multi-source composition (#416, #396), enterprise-managed auth, arbitrary generated executable code.
- Changing the production homepage (HOLD) or the first-SKU decision (#428).
- Fixing the non-conforming spike template fields of #430 itself. This is recorded as an open question.

## Open questions

- #430 does not match `.github/ISSUE_TEMPLATE/spike.yml` on main: its title prefix is `spike(product):` rather than `spike: `,
  the body has no `Source:`, `Question:`, `Outcomes:`, `Lifecycle:`, `Related:` or `Why mctl:` block, and only `spike:scout` is
  applied. AGENTS.md says a non-conforming spike must be fixed before intake. The owner's explicit one-run GO is taken
  to supersede that for this run only. The issue should be brought into conformance before any further intake.
- Web pilot host: mctl-web (`57738cb`) is a Nuxt marketing site with no MCP client, renderer or account session for end users.
  Which surface would host the web path (mctl-web, mctl-portal/Backstage, a page on tg.mctl.ai, or the Workspace of #416) is
  undecided. The proposal assumes it is decided by the owner of #416/#393 and records it as a gate for the next approval.
- Account binding: MCTL end-user identity resolves in mctl-api `internal/principals` (ZITADEL, `ResolveCustomer`). The
  existing saved-dashboard store is keyed to mctl-telegram `users(id)`. Which service owns a principal-scoped UI-definition
  store is undecided. The proposal does not create one.
- Generic BYO-URL connectors are owned by mctl-telegram#1048, and PA Phase 1 is catalog-only (ADR 0011). Whether the pilot
  waits for #1048 or gets a narrower carve-out is an owner decision.
- Neither projects.mctl.ai nor argocd.mctl.ai is a usable "existing authorized MCTL non-UI endpoint" for the fixture. Both
  authenticate with a Cloudflare Access JWT (team `mbank`) rather than standard MCP OAuth, and both serve real data. The
  proposal therefore uses a controlled synthetic fixture only. Whether a synthetic-data deployment of either is wanted later
  is open.
- Libertex beta: transport, auth, terms, rate limits and redistribution rights are unverified. It stays a schema-level
  compatibility example only.
- Competitor facts (pricing, licenses, features of ext-apps, MCPJam, MCPG, OpenMCP, Power Apps, FastMCP/Prefab, Widgetry,
  Charming, A2UI) cannot be verified in this run because no external requests are authorized. The report must list them as
  unverified with the source URLs and no dates asserted.
