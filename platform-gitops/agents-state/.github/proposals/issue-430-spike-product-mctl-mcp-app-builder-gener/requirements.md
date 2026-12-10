# MCTL MCP App Builder: functional web fixture plan, Edit with AI, semantic bindings and gated pilot design (mctlhq/.github#430, revision 2)

## Context

Issue mctlhq/.github#430 (parent #427 commercialization, first-SKU comparison in #428) asks whether MCTL should offer an
"App Builder". A developer points it at an existing headless MCP server and describes a task in their own words, for
example "Show open tasks with a filter by assignee". The Builder then returns a working interactive UI over that server's
tools. The issue compares four ways to deliver it: an exported MCP App (variant A), a hosted overlay (B), an A2UI document
(C), and a deterministic schema-to-form baseline against agent-assisted design (D).

On 2026-11-29 the owner returned REVISE on the first proposal, which this document replaces. The scope was too small: it
stopped at an offline Python model. This revision keeps that proposal's pinned code inventory, its reuse and security
analysis and its addenda, and adds three things:

- **(P1)** A concrete plan for a real end-to-end browser fixture. It runs against a controlled synthetic MCP tasks server.
  The user writes a free-form prompt, one bounded real model call produces typed bindings, and those bindings are
  validated. The fixture has an interactive table, filter and Refresh, a saved definition, a source oracle and correlated
  traces.
- **(P1)** A mandatory free-form "Edit with AI" step. It produces a candidate preview, then either Cancel or an atomic
  Apply that creates a new version, with an optimistic conflict check across browser tabs. The applied version is then
  reopened the next day after a fresh login.
- **(P2)** A strict default when a tool has no `outputSchema`, and all three Libertex synthetic semantic cases.

It also asks for new estimates, done separately for the web fixture and for the blind external OAuth pilot.

What is authorized: one replacement Investigator run. Nothing in this proposal authorizes an implementer, a model
experiment, live OAuth, external calls, a pilot, deployment, publication, a new service or spend.

The implementable deliverable is therefore research artifacts in `mctlhq/.github`, following the repository's spike
conventions:

- a spike report;
- an offline stdlib reference model, kept as a subordinate semantic and security unit test;
- a SpikeDefinition;
- a CI step;
- a fixture runbook detailed enough that a separately approved execution could build and run the browser fixture without
  re-deciding scope.

The real model run, and any code in mctl-telegram or mctl-api, are named future executions. Each needs its own owner GO
and budget.

## User stories

- AS the owner I WANT a buildable plan for an end-to-end browser fixture. It should name the concrete repository, the
  owner, the integration seams with #416, #393 and mctl-telegram#1048, the blockers, a model budget and call ceiling, and
  the stop conditions. SO THAT my first decision can be a GO or no-GO on one controlled functional test, separate from any
  external pilot.
- AS a developer in the fixture I WANT to type "What would you like to build?" in my own words and get a working table,
  filter and Refresh over real synthetic tool data. SO THAT the evidence is a working app, not a mock, a screenshot or a
  recorded transcript.
- AS a developer I WANT a compact "Edit with AI" action ("What would you like to change?"). It should show a candidate
  preview over the same authorized data and explain which requested changes it cannot make. Cancel should leave my app
  untouched, and Apply should save a new version atomically. SO THAT I can revise an app without risking the working one.
- AS a security reviewer I WANT the same rules on every create, edit, reopen, filter and refresh path:
  - tool descriptions and annotations are untrusted;
  - SSRF and DNS rebinding are blocked;
  - no upstream token reaches an iframe, the model or a bundle;
  - revocation, schema drift and cross-account reads fail closed;
  - edits never grant tools or scopes.

  SO THAT no phase assumes a control that does not exist.
- AS a product owner I WANT the metrics measured exactly as defined: Time to First Useful App, Semantic Accuracy, Cost per
  Useful App (failed attempts included) and Next-Day Return (technical reopen separated from voluntary return). SO THAT
  feasibility evidence is never presented as market validation and no product variant is favoured before evidence exists.
- AS a reviewer I WANT the three Libertex synthetic semantic cases shown as persisted generic bindings and executed by one
  generic runtime. SO THAT domain correctness (percent change, candle interval, timestamps and truncation) is shown to come
  from bindings rather than from domain-specific renderer branches.

## Acceptance criteria (EARS)

### Report and trace

- WHEN the spike report `docs/spikes/mcp-app-builder.md` is merged THE SYSTEM SHALL contain a trace table for "Show open
  tasks with a filter by assignee". Each row SHALL cite repo@SHA and file:line, or say `missing`. Each row SHALL carry
  exactly one label: `code-confirmed`, `test-confirmed`, `reuse candidate` or `missing`. The table SHALL cover:
  - sign-in, URL submission, egress check, auth discovery, OAuth, tool and schema discovery;
  - generation, validation, persistence, render, verification;
  - edit, apply, cancel, conflict;
  - next-day login, reopen, filter, refresh, revocation, drift and cross-account access.
- WHEN a trace row is written THE SYSTEM SHALL NOT label as `code-confirmed` a capability that was only read in
  documentation.
- WHEN the report states a deployed fact THE SYSTEM SHALL name the gitops path or read-only mctl tool call it came from.
  An unobserved fact SHALL be recorded as unobserved, never as absent, and no claim SHALL rest on an HTTP error.

### Browser fixture plan (runbook section of the report)

- WHEN the fixture runbook is written THE SYSTEM SHALL name the host repository and its owner, the code seams it reuses
  (file:line) and the blockers. It SHALL also state the decision each of #416, #393 and mctl-telegram#1048 must make
  before execution, and SHALL introduce no new service, gateway or token store.
- WHEN the fixture runs (future, separately approved) THE SYSTEM SHALL use:
  - a controlled synthetic MCP tasks server with a known oracle;
  - a free-form user prompt;
  - at least one real, bounded model call per create and per edit, producing a candidate definition validated before
    preview;
  - an interactive table, filter and Refresh in a browser;
  - a saved definition;
  - correlated traces.

  Recorded model outputs SHALL be used only for repeatable regression tests and SHALL NOT be the sole functional evidence.
- WHILE a fixture model call is made THE SYSTEM SHALL enforce a per-call output-token cap, a per-attempt call ceiling, a
  per-run call ceiling and a USD cap stated in the runbook. It SHALL stop the run when any cap is reached and record the
  attempt as failed. It SHALL never retry silently past a ceiling.
- WHEN the model returns a candidate THE SYSTEM SHALL accept only the typed definition format: no HTML, no script, no
  expressions beyond the fixed path and filter grammar, and no tool or argument outside the connection's read allowlist
  and declared schemas. Any other output SHALL be rejected with a named reason.

### Semantics and bindings

- WHEN the reference model `docs/spikes/mcp-app-builder/model.py` is given the synthetic tasks tool list, the response
  pages and a definition (deterministic baseline or a recorded model candidate) THE SYSTEM SHALL produce rows, an open-task
  count and per-assignee filter results that equal `fixtures/oracle.json` exactly.
- IF a binding names a field absent from the tool's declared `outputSchema` THEN THE SYSTEM SHALL reject the binding with a
  named reason.
- IF a tool declares no `outputSchema` THEN THE SYSTEM SHALL reject it by default (`no_output_schema`). It SHALL NOT infer
  fields, types, requiredness, completeness or semantic meaning from a sample response, a description or an annotation.
- WHERE the user-confirmed structured-sample mapping mode is assessed THE SYSTEM SHALL describe it as gated and off by
  default. In that mode every field is optional and nullable, completeness is unknown, the mapping carries `provenance:
  user_confirmed_sample`, and every read is validated against the confirmed mapping and fails closed on mismatch. The
  report SHALL record the mode's fixture verdict (DEFER, with the stated reason) unless evidence justifies otherwise.
- IF the intent's notion of "open" cannot be mapped to a declared enum or boolean without guessing THEN THE SYSTEM SHALL
  return `ambiguous` with the candidates and SHALL NOT persist a definition.

### Edit with AI, versions and conflicts

- WHEN the user submits a free-form change request THE SYSTEM SHALL generate a candidate revision from the current applied
  version and the connection's authorized schemas only. It SHALL show a preview over the same authorized data and list
  each unsupported or ambiguous requested change with its reason. For example, sorting by due date is declined because the
  schema has no due date.
- WHEN the user selects Cancel THE SYSTEM SHALL discard the candidate and leave the applied version, its bindings and its
  version number byte-identical.
- WHEN the user selects Apply THE SYSTEM SHALL persist the candidate as version N+1 atomically, but only if the stored
  current version still equals the candidate's base version.
- IF the stored version differs from the candidate's base version (for example, a second tab applied first) THEN THE
  SYSTEM SHALL refuse with `version_conflict`, keep the newer version and show it to the user. It SHALL NOT merge or
  regenerate automatically.
- WHILE a revision is generated, previewed or applied THE SYSTEM SHALL preserve owner, source identity, grant reference,
  read allowlist, schema hashes and provenance. It SHALL NOT add a tool, scope or source that the base version's
  connection does not already authorize.
- WHEN a user restores an earlier version THE SYSTEM SHALL append a new version copied from it, make no model call and
  keep the history append-only.

### Runtime: reopen, filter, refresh

- WHEN a saved app is reopened, filtered, sorted, paginated or refreshed THE SYSTEM SHALL make zero Builder-side model
  invocations, failures included. It SHALL emit one trace record per operation with a correlation id, the definition
  version and `builder_model_calls = 0`. Upstream server model usage SHALL be reported as unobserved, never as zero.
- WHILE a definition is refreshed THE SYSTEM SHALL revalidate the grant (present, unrevoked, same principal, same source
  identity) before every bound call. IF the grant is revoked or expired THEN THE SYSTEM SHALL stop with `reauth_required`
  and SHALL NOT present stale rows as current.
- IF a pinned input or output schema hash differs from the source's current schema THEN THE SYSTEM SHALL mark
  `schema_drift`, refuse the refresh and SHALL NOT regenerate silently.
- IF a tool output violates its declared schema, exceeds the size or page bound, or contains markup THEN THE SYSTEM SHALL
  reject it or escape it as text, and SHALL never pass it to the renderer as executable content.
- IF a definition binds a tool that is not on the connection's explicit read allowlist THEN THE SYSTEM SHALL reject it,
  whatever its `readOnlyHint` says.
- IF principal B loads, edits, applies, refreshes or enumerates principal A's app, or two sources expose the same tool
  name, THEN THE SYSTEM SHALL refuse the cross-account access and keep tool identity as (source id, tool name).
- WHEN a source URL is validated THE SYSTEM SHALL refuse:
  - non-https URLs;
  - private, loopback, link-local and metadata addresses;
  - redirects on MCP calls;
  - a check-to-connect resolution change.

### Libertex synthetic semantic cases (schema-level only)

- IF a prompt asks for percent change and the bound quote tool supplies only rate, spread, timestamp and is_market_open
  THEN THE SYSTEM SHALL omit the change column and explain why. It MAY produce one only through a fixed formula catalog
  entry with an explicit reference binding, period, reference timestamp and formula.
- WHEN candle history is bound THE SYSTEM SHALL persist the view date range and the candle interval as separate
  parameters. The interval SHALL be an exact, case-sensitive value from the declared enum, and `M1` SHALL be monthly
  candles, never a one-month view. The system SHALL also persist an explicit limit, and SHALL mark the result `truncated`
  when the returned rows reach the limit or the source signals truncation.
- WHEN quotes or calendar rows are refreshed THE SYSTEM SHALL:
  - show the source quote timestamp separately from fetch time;
  - show closed-market and stale status from bound fields and a user-set threshold;
  - say so when data is unchanged;
  - mark truncated or omitted calendar results incomplete;
  - preserve nulls as nulls, never as zero.
- WHILE any of these cases runs THE SYSTEM SHALL use the one generic runtime with no domain-specific renderer branch. A
  manual fix or a domain branch SHALL be recorded as a measured gap.

### Metrics, estimates, recommendation

- WHEN metrics are defined THE SYSTEM SHALL use these definitions:
  - Time to First Useful App ends on user confirmation against the source oracle.
  - Semantic Accuracy records expected and actual values per value, relationship and filter, plus manual corrections.
  - Cost per Useful App includes failed attempts, regenerations, edits and runtime.
  - Edit Success records whether the applied revision is correct against the oracle and lists the declined requests.
  - Next-Day Return separates technical reopen from voluntary return for a real task.
- WHEN estimates are given THE SYSTEM SHALL state the web fixture and the incremental blind external OAuth pilot
  separately. Each SHALL include its dependencies, the version, Apply and Cancel cost, the model budget and call ceiling,
  and the stop conditions. The stale 8-12 and 15-25 engineer-day figures SHALL NOT be reused.
- WHEN the report recommends THE SYSTEM SHALL give exactly one of GO, REVISE or DEFER for the controlled functional
  fixture only. The blind pilot and export or host compatibility SHALL be separate later decisions. The product verdict
  (EXPORT_FIRST, HOSTED_OVERLAY, REUSE_EXISTING, WORKSPACE_ONLY, DEFER) SHALL remain `proposed` with no leading option.
- WHEN `roadmap/spikes/mcp-app-builder.yaml` is added THE SYSTEM SHALL pass `roadmap/scripts/validate.py` with lifecycle
  `proposed`, issue mctlhq/.github#430, the five product outcomes and no `decision` block.
- WHILE this proposal is implemented THE SYSTEM SHALL make no network call, OAuth flow, MCP connection, model call or
  payment, and SHALL use synthetic data only.

## Out of scope

- Executing the browser fixture, making any real model call, or writing any code in mctl-telegram, mctl-api, mctl-web or
  mctl-portal. These are the future execution, with separate GO and budget.
- Any live connection, OAuth, tool call or data retrieval against any server. This includes projects.mctl.ai,
  argocd.mctl.ai, tg.mctl.ai, https://mcp-beta.libertex.org/mcp and OpenProject (#431).
- The blind external pilot, interviews, outreach, pricing tests, Creem/seller-access (#1197), export packaging,
  two-host MCP Apps compatibility, hosted overlay and publication.
- A universal A2UI runtime, multi-source composition (#416, #396), write tools, enterprise-managed auth, arbitrary
  generated executable code, investment advice, trading, and news republication.
- The production homepage (HOLD) and the first-SKU decision (#428).
- Fixing the non-conforming spike template fields of #430. This is recorded below.

## Open questions

- **Spike template conformance.** #430 does not match `.github/ISSUE_TEMPLATE/spike.yml` on main: its title prefix is
  `spike(product):` instead of `spike: `, it has none of the Source/Question/Outcomes/Lifecycle/Related/Why mctl blocks,
  and it carries only `spike:scout`. The owner's explicit one-run GO is taken to supersede AGENTS.md for this run only.
  The issue should be brought into conformance before any further intake.
- **Host and account binding.** The candidate host is mctl-telegram's existing browser surface on tg.mctl.ai
  (`internal/web`, Telegram browser sign-in). It is keyed to mctl-telegram `users(id)`, not to an MCTL principal
  (mctl-api `internal/principals/link.go:456`). The fixture can run on that account. Whether the pilot's "MCTL account" must
  be the mctl-api principal is a decision for #416/#393, and it is listed as a pilot blocker.
- **Connector scope.** #1048 owns BYO-URL connectors, and PA Phase 1 is catalog-only (mctl-telegram ADR 0011). The fixture
  needs one non-catalog server, the controlled fixture URL, pinned in config. Whether #1048 accepts that fixture-only
  exception is an owner decision.
- **Fixture reachability.** mctl-telegram's netsafe refuses private addresses (`internal/netsafe/netsafe.go:112`), so the
  fixture MCP server needs a public-DNS hostname with real TLS. A test-only allowance for the cluster address would
  weaken the control under test. The runbook assumes a public fixture hostname. The hostname itself is not chosen, and no
  hostname is invented here.
- **Model provider and budget.** The provider and model for the fixture are not specified. The runbook proposes caps and
  leaves the provider to the execution GO.
- **Libertex.** Transport, auth, actual discovery schemas, interval enum values, terms, rate limits and redistribution
  rights are unverified. It remains a schema-level synthetic example only.
- **Competitor facts.** Pricing, licenses and features cannot be verified without external requests. They are listed as
  unverified with their source URLs.
- **Old proposal digest.** The previous proposal's GitOps commit and digest were not inspected for review state in this
  run. Independent review must bind this revision's new `gitops_commit` and `content_digest`.
