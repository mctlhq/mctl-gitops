# Design: issue-430-spike-product-mctl-mcp-app-builder-gener

Revision 2. This replaces the proposal that the owner sent back with REVISE on 2026-11-29. It keeps the earlier trace,
reuse analysis and security analysis, and re-pins them to newer commits. On top of that it adds four things:

- a buildable plan for an end-to-end browser fixture that uses a real bounded model call;
- Edit with AI, with versioned Apply, Cancel and conflict handling;
- the strict default for tools without an outputSchema;
- the three Libertex semantic cases.

It also gives new estimates.

## Current state

### This repository (`mctlhq/.github` @ `233dc60548ae628b3a9a6804d15fd85dd90adf48`)

- **Spike conventions.** Each spike has these parts:
  - A report at `docs/spikes/<name>.md`.
  - An optional offline stdlib reference model. The template is `docs/spikes/finance-assistant/` with `fixtures/` and
    `tests/`.
  - A `SpikeDefinition` in `roadmap/spikes/<name>.yaml`, validated against `roadmap/schemas/spike-definition.schema.json`.
    The schema's lifecycle enum is at line 35. `decided` requires `decision`, and any other lifecycle forbids it (lines
    122-124).
  - An AGENTS.md "Spikes" entry.
- **Tests in CI.** `.github/workflows/workflow-tests.yml` lists path filters (lines 26 and 46) and runs
  `python3 -I -m unittest discover -s docs/spikes/finance-assistant/tests -v` (line 71).
- **Related MCP Apps work.** `roadmap/spikes/tg-mcp-app-live-validation.yaml` (parked host matrix) and
  `docs/spikes/agent-ui-ag-ui.md`.
- **Spike template.** `.github/ISSUE_TEMPLATE/spike.yml` sets title `spike: ` and labels `spike:scout`, `agents:intake`.
  #430 does not conform (see the Open questions in requirements.md).

### Pinned sources

These are shallow clones of main, read-only, kept outside the proposal directory:

| Repository | Commit | Notes |
|---|---|---|
| mctl-telegram | `844e1de874a0150140f07db1ade12a6ef10760bd` | Commit date 2026-11-29. The previous proposal pinned `13fd2333`; the line numbers below were re-checked at `844e1de`. |
| mctl-api | `2ac976af29ae71690b1cae1f9bd991cece88d5d7` | |
| mctl-web | `57738cb4e778dee62687e5a4543f405ac378ca33` | |
| mctl-portal | `504adbf8715439d8` | From the previous run; not re-cloned. |

The deployed mctl-telegram image is `0.151.0`, so main may be ahead of production.

### Trace: "Show open tasks with a filter by assignee", from remote URL to next-day reopen

| # | Step | Status | Evidence |
|---|------|--------|----------|
| 1 | Sign-in on the web | reuse candidate | mctl-telegram `internal/web/account.go:120` `isBrowserSignIn`: a browser Telegram sign-in token minted by tg.mctl.ai, which is a real web session surface (`internal/web/manage.go`, `internal/web/account.go:162` `Register`). The MCTL principal is mctl-api `internal/principals/link.go:456` `ResolveCustomer`. mctl-web is a Nuxt marketing site with no end-user session. |
| 2 | Enter an arbitrary remote MCP URL | missing | The server set is a closed enum: mctl-telegram `internal/pa/connection/state.go:26-31` (`ServerTG`, `ServerAlice`). ADR 0011 states "Custom servers by URL stay with #1048". |
| 3 | SSRF, private IP, redirect, rebinding | reuse candidate, test-confirmed | `internal/netsafe/netsafe.go:112` `PublicAddr`, `:137` dial-time `controlPublic` (checks the connected address), `:224` `ReadLimited`. `internal/pa/egress/egress.go`: the MCP purpose allows https only, a single host and no redirects. Tests: `netsafe_test.go`, `egress_test.go`. |
| 4 | Discover the auth surface; fail closed on unsupported auth | reuse candidate, test-confirmed | `internal/mcpprobe/oauthprobe.go:29` `probeOAuth`: protected-resource and AS metadata, the `WWW-Authenticate` challenge, unauthenticated only. |
| 5 | Delegated OAuth (PKCE S256, RFC 8707, RFC 9207, pinned issuer) | reuse candidate, test-confirmed, catalog-only | `internal/pa/linking/linking.go:157` `ServerConfig` (one pinned issuer per catalog server), `:550` `Callback`. `metadata.go` `ParseASMetadata` refuses an issuer mismatch. Linking is bound to Telegram `initData`. |
| 6 | Server-side token custody | reuse candidate | `internal/pa/connection/secret.go`, `kek.go`. `internal/pa/connector/mcpclient.go:17-23`: the bearer is opened server-side for one call and never returned. |
| 7 | `tools/list` with pagination and schema capture | code-confirmed, catalog-only | `mcpclient.go:50` `maxListPages = 20`, `:185` loop, `:206` overflow error. `:86` `NewEndpoint` enforces https and an exact host. `internal/pa/catalog/doc.go:38`: title, outputSchema and `_meta` are not compared. outputSchema is not captured. |
| 8 | Descriptions and annotations treated as untrusted | code-confirmed, test-confirmed | `internal/pa/catalog/doc.go`: a changed description or annotation denies the tool, and the model sees only catalog-authored text. |
| 9 | Generate a definition from a free-form prompt | missing | No generator exists. The closest code is `save_dashboard_template` (`internal/mcp/dashboard_tools.go:165`), where a model authors `tg-dashboard/v1` for Telegram tools only. |
| 10 | Bounded model call (token cap, budget, cost) | reuse candidate | `internal/agentworker/openaiclient.go:144` `OpenAIClient`, `:150` `MaxOutputTokens` sent as `max_tokens`. `:117` `ChatUsage`. `prices.go:9` `Prices.Cost`. `finishrun.go:96` `jobBudget` (job cap). `openairunner.go:141-158`: "Unknown spend is not zero spend" and `error_max_budget`. `claudeinvoker.go:252` `--max-budget-usd`. |
| 11 | Validate the definition (typed bindings, read allowlist, bounded args) | reuse candidate (pattern), test-confirmed | `internal/dashboard/validate.go:95` `Parse` (size bound, JSON Schema), `:184` non-allowlisted tool refused, `:205` non-allowlisted action refused, `:215` `checkArgs`. `schema.json:72` tool enum, `:92` filter `op` in `eq,neq,in,gt,contains`. Tests: `validate_test.go`. The allowlist is hard-coded for Telegram. |
| 12 | Persist under the account | reuse candidate (partial) | `internal/db/db.go:1200` `dashboard_templates(user_id, template_id, title, body, updated_at)`, primary key `(user_id, template_id)`. There is **no version column and no history**, so Apply, Cancel, conflict and restore are missing. mctl-api has no UI-definition store. |
| 13 | Optimistic concurrency | reuse candidate (pattern) | mctl-api `internal/api/handlers_work_items.go:508,661` and `handlers_execution_requests.go:167` `expected_state_version`. This is the contract pattern for Apply's base-version check. |
| 14 | Trusted renderer | reuse candidate (MCP Apps), missing (web, A2UI) | `internal/mcpui/workspace.go:9` `ui://mctl-telegram/workspace-3.html` (versioned, with legacy aliases at `:12`, `:15`). mctl-api `internal/mcp/stats.go:44,134` `_meta.ui.resourceUri`. `docs/reports/telegram-dashboard.md:22`: "The real A2UI renderer is not embedded", and the CSP allows no origin. `internal/web/csp_scripts_test.go` enforces the web CSP. No web table, filter or chart renderer exists. |
| 15 | Verify against the source | missing | This is a protocol item: oracle comparison and correction log. |
| 16 | Edit with AI, preview, Apply, Cancel, restore | missing | No revision concept exists (row 12). |
| 17 | Next-day reopen, filter, refresh with zero Builder model calls | reuse candidate (pattern) | The dashboard App polls through the host with no model in rendering (`telegram-dashboard.md`). No per-operation `builder_model_calls` telemetry exists. mctl-api `internal/usage/store.go:243` `IngestAs` and `:628` `Summary` form the usage ledger, the correlated-zero join target. |
| 18 | Revocation and expiry | reuse candidate, test-confirmed | `internal/pa/cancel_on_revoke_test.go`, `connection/expiry_test.go`, `linking.go:924` `ExpireStale`, `internal/web/account_pa_revoke_test.go`. |
| 19 | Schema drift | reuse candidate, test-confirmed (input schema only) | `internal/pa/catalog/pin.go` `Observe` and `pin_test.go`. Output-schema drift is not detected (row 7). |
| 20 | Cross-account access and namespace collision | reuse candidate | `mcpclient.go:81-85` (gateway prefixing breaks pins). Identity comes from the job row (ADR 0011). The `(user_id, template_id)` key. |
| 21 | Host-side App tool visibility | gap (host-dependent) | `docs/plans/telegram-workspace.md`: MCP gives no trusted signal that separates an iframe call from a model call. |

**Conclusion.** The building blocks for a fixture are already in one service: mctl-telegram. It has:

- a browser sign-in web surface;
- egress and netsafe controls;
- an MCP client with bounded listing;
- the OAuth linking pattern;
- the schema pin;
- the template validator pattern;
- a bounded model client with cost accounting;
- a CSP-locked renderer pattern;
- revocation tests.

What is missing: a non-catalog connection, outputSchema capture, a generic definition schema and validator, a generator,
a versioned store, a web table/filter/chart renderer, Edit with AI, and zero-model-call telemetry. MCTL-principal account
binding is a pilot blocker, not a fixture blocker.

### Deployed state checked

- `mctl_get_service_config(labs, mctl-telegram)`: image `0.151.0`, host `tg.mctl.ai`, base-service, `hasDatabase: true`.
  Checked this run.
- `services/labs/mctl-telegram/values.yaml` (previous run, gitops): `MCP_APPS_ENABLED: "true"` and
  `MCP_APPS_WORKSPACE_ONLY: "true"`, with no `PA_SERVER_*` flags. This run re-grepped it for `OPENAI|PA_MODEL|MODEL` and
  found no match, so the provider for any future fixture is not visible in that file. That is not evidence that none is
  configured elsewhere, for example in Vault or in `services/labs/agent-worker-pa-preview`, which was not inspected.
- `mctl_get_service_status(labs, projects-mcp)` and `(labs, argocd-mcp)` (previous run): both use Cloudflare Access JWT
  (team `mbank`), not MCP OAuth, and both serve real data. Neither is usable as a synthetic source. Not re-checked this
  run.
- Not observed:
  - whether `0.151.0` matches `844e1de` for the cited files;
  - live MCP Apps rendering (mctl-telegram#650);
  - the Cloudflare Portal configuration (#396);
  - the Libertex beta endpoint (no external calls authorized).

  These are unobserved, not absent.

## Proposed solution

The implementer delivers research artifacts in `mctlhq/.github` only. The browser fixture is specified to build-ready
detail, and executing it is a separate GO.

### 1. Spike report `docs/spikes/mcp-app-builder.md`

The report has these sections:

1. Authorization boundary.
2. The trace (above), re-verified at merge.
3. Semantics side by side for tasks, then for the Libertex cases.
4. The Edit with AI and revision model.
5. Variant A/B/C/D comparison after the semantics.
6. A competitor map. Every row is marked `unverified`. The map separates scaffolding (ext-apps add-app-to-server,
   FastMCP/Prefab), template gateways (MCPG), general generators (MCPJam, Widgetry, Charming, Power Apps) and arbitrary-MCP
   overlay (OpenMCP).
7. Trust boundaries.
8. The browser fixture runbook (section 5 below).
9. The blind pilot protocol.
10. Metrics.
11. Estimates.
12. The recommendation.

No product variant is presented as leading.

### 2. Semantics side by side (synthetic)

Fixture tool `list_tasks`, which the fixture server declares:

```
inputSchema:  {status?: enum[todo,in_progress,done,cancelled], assignee_id?: string,
               priority?: enum[low,normal,high], cursor?: string, limit?: int 1..100}
outputSchema: {items: [{id: string, title: string, status: enum[todo,in_progress,done,cancelled],
                        priority: enum[low,normal,high],
                        assignee: {id: string, display_name: string} | null,
                        updated_at: string(date-time)}],
               next_cursor: string | null}
list_users:   outputSchema {items: [{id, display_name}], next_cursor}
```

The schema has no due-date field, on purpose, so the edit case below can show a declined request.

The persisted definition is non-normative. The envelope is `mctl.app-builder.view/v0`, one row per version:

```
{ "schema": "mctl.app-builder.view/v0", "app_id": "app_...", "version": 1, "base_version": null,
  "owner": "<account id>", "created_by": "create", "prompt_sha256": "...",
  "generation": {"model_call_ids": ["mc_..."], "validator": "v0", "declined": []},
  "source": {"id": "src_fixture_tasks", "url_sha256": "...", "issuer": "<pinned>", "grant_ref": "<opaque>",
             "read_allowlist": ["list_tasks", "list_users"]},
  "bindings": [{
     "id": "tasks", "tool": {"source": "src_fixture_tasks", "name": "list_tasks",
                             "input_schema_sha256": "...", "output_schema_sha256": "..."},
     "args": {"limit": 50}, "paginate": {"cursor_arg": "cursor", "next": "$.next_cursor", "max_pages": 10},
     "rows": "$.items[*]",
     "predicate": {"field": "status", "op": "in", "value": ["todo", "in_progress"],
                   "provenance": "enum:status; open := not in {done,cancelled}; user-confirmed in preview"},
     "columns": [{"key":"title","path":"$.title","type":"string"},
                 {"key":"status","path":"$.status","type":"enum"},
                 {"key":"assignee","path":"$.assignee.display_name","type":"string","nullable":true,
                  "null_label":"Unassigned"}],
     "filters": [{"id":"assignee","column":"assignee","op":"eq",
                  "options_from":{"tool":"list_users","path":"$.items[*].display_name"},
                  "pushdown":{"arg":"assignee_id","path":"$.assignee.id"}}] }],
  "components": [{"type":"metric","label":"Open tasks","value":"count(tasks)"},
                 {"type":"filter","ref":"assignee"},{"type":"table","binding":"tasks"}],
  "refresh": {"mode":"manual","model":"none"},
  "authz": {"revalidate":"every_call","on_revoked":"reauth_required","on_schema_drift":"refuse"} }
```

The report explains each semantic choice:

- **Open predicate.** Built only from a declared enum subset, and confirmed in the preview. A free-text status gives
  `ambiguous`.
- **Paths.** Resolved against outputSchema only.
- **Nulls.** A null assignee is shown as "Unassigned" and is never dropped.
- **Pagination.** Bounded. Reaching the bound marks the result `incomplete`.
- **Filter pushdown.** Used only when the input schema declares the argument. Pushdown and client-side filtering must give
  the same result in the oracle.
- **Refresh.** Replays the bindings with `model: none`.
- **Tool identity.** Always (source, name, schema hashes).
- **Authorization.** Revalidated per call, never taken from annotations.
- **Rejected at validation.** Write or unknown tools, tools off the allowlist, unknown arguments, an unbounded limit,
  expressions beyond the fixed grammar, and any HTML or script component.

**No outputSchema (P2).** The default is strict: `rejected: no_output_schema`.

The report assesses a gated `user_confirmed_sample` mode. It reads only `structuredContent`, never text content. The
user confirms every field path and type. Every field is optional and nullable, and completeness is `unknown`. Every later
read is validated against the confirmed mapping, and a mismatch gives `schema_mismatch`. The binding carries
`provenance: user_confirmed_sample` and the UI shows an uncertainty marker. The mode never infers requiredness, enum
closure, semantic meaning (for example that a field means "open") or completeness from one example.

**Fixture verdict for the mode: DEFER.** Three reasons:

- the fixture server declares outputSchema, so the mode adds validation surface with no fixture evidence behind it;
- how often tools lack an outputSchema is unknown;
- per-read validation of an unconfirmed shape is a new attack surface for a malformed or hostile server.

Re-entry criterion: the blind pilot's discovery step records the share of permitted tools that lack an outputSchema. If
that share blocks useful apps, the mode gets its own approval.

**Format comparison, after the semantics.**

- A2UI carries components and data references, but not authorization, pagination, drift, provenance or version fields.
- An MCP Apps HTML bundle is a delivery vehicle for a fixed renderer. It is not a place for per-app generated code.
- The fixture carrier is a JSON envelope with an A2UI-compatible component subset: metric, filter, table and line chart.
  No A2UI runtime is required. Whether to adopt the vocabulary stays with #396.

### 3. Edit with AI and the revision model

The flow is: Create, then Edit with AI, then preview, then Apply or Cancel, then Use.

- **Trigger.** A compact "Edit with AI" button opens a single "What would you like to change?" field. There is no chat
  panel.
- **Generator input.** The applied version N, the connection's authorized schemas, the read allowlist and the change
  text. Nothing else: no prior chat and no tool output text in the prompt. Tool output used for preview is fetched by
  the runtime, not by the model.
- **Candidate.** A full definition with `base_version: N` and a `declined[]` list of `{request, reason}`. It is validated
  like a create. It is held server-side as an ephemeral candidate with a TTL, under the same owner, and is not visible to
  any other account.
- **Preview.** Rendered by the same runtime over the same grant. Declined items are shown inline. Example: the change
  "Also filter by priority and sort overdue tasks first" adds a priority filter and returns `declined: [{"request":
  "sort overdue first", "reason": "no due-date field in list_tasks outputSchema"}]`.
- **Invariant check before Apply.** `owner`, `source`, `grant_ref`, `read_allowlist` and the schema hashes must equal
  those of version N. Any widening gives `scope_change_refused`.
- **Apply.** A single transaction: `INSERT version N+1 ... WHERE current_version = N`, which advances the current pointer.
  If zero rows are affected the result is `version_conflict`: the newer version is returned, the candidate is discarded,
  and any regeneration is a new, metered, user-initiated edit. This follows mctl-api's `expected_state_version`
  contract.
- **Cancel.** Deletes the candidate. The applied version, bindings and version number stay byte-identical, and a test
  compares them by hash.
- **Restore.** Appends version N+1 copied from version K. It makes no model call. History is append-only.
- **Store.** The proposed fixture tables are `app_definitions(owner_id, app_id, current_version, ...)` and
  `app_definition_versions(app_id, version, base_version, body, body_sha256, created_by, created_at)`, plus an
  ephemeral `app_candidates` table. They sit beside `dashboard_templates`, not in place of it, and do not widen the
  Telegram PoC.
- **Conflict test.** Tabs A and B both open v1 and each generates a candidate. A applies and gets v2. B's Apply returns
  `version_conflict` and shows v2. The stored history is v1 and v2 only.

### 4. Libertex synthetic semantic cases (schema-level, generic bindings)

The fixture file `fixtures/libertex_schema_example.json` is synthetic, marked unverified, and includes the four tools
`search_instruments`, `get_current_quotes`, `get_candles_history` and `get_economic_calendar`. One generic runtime
executes all three cases.

1. **Quotes and percent change.** The quote outputSchema has `rate`, `spread`, `timestamp` and `is_market_open`. The
   prompt "show daily change %" produces bound columns symbol, rate, spread and source timestamp, and `declined: [{"request":
   "daily change %", "reason": "no reference price; formula, period and reference timestamp not derivable"}]`. A derived
   column is allowed only through a fixed formula catalog entry:
   `{"derived":{"fn":"pct_change","current":"$.rate","reference":{"binding":"prev_close","path":"$.close"},"period":"P1D","reference_ts":"$.time"}}`.
   The reference binding must itself be a validated `get_candles_history` binding. The fixture expects omission.
2. **History: range versus interval.** The view range and the candle interval are persisted as separate parameters:
   `{"args":{"interval":"M1","from":"$view.range.from","to":"$view.range.to","limit":12},"interval_meaning":
   "monthly candles (schema description, unverified, confirmed by user in preview)"}`. `interval` must be an exact,
   case-sensitive member of the declared enum. A prompt asking for "one month of data" binds `from` and `to` to one
   month with a sub-monthly interval and never `M1`. The sample request is range 2026-01-01..2026-06-30 with `M1`, and
   the expected answer is six synthetic rows. With `limit: 3`, three rows come back with `truncated: true`.
3. **Refresh honesty.** The binding declares generic freshness rules:
   `{"freshness":{"source_ts":"$.timestamp","open_flag":"$.is_market_open","stale_after_sec":900}}`. The runtime shows
   `source time` and `fetched at` separately, "Market closed" when the flag is false, "Stale" past the user-set
   threshold, and "No change since <previous fetch>" when the body hash is unchanged. For the calendar, a truncation
   signal or a row count equal to the limit gives `incomplete`. Null `actual`, `forecast` and `previous` show as
   "n/a (null)", never as 0. The trace shows `builder_model_calls = 0`.

Each case is rendered by component type only. There is no branch on tool or source name, and a test asserts that the
runtime has no such branch. Any manual fix is a recorded gap. No investment advice, trading or republication is
involved.

### 5. Browser fixture runbook (future execution, separate GO)

**Host and owner.**

- The candidate host is mctl-telegram on tg.mctl.ai. It is the only service that already has a browser sign-in
  (`internal/web/account.go:120`), the MCP client and egress controls, the validator pattern, a bounded model client and
  a CSP-tested web layer.
- The new code would be a package `internal/appbuilder`, a page `internal/web/appbuilder.go`, a fixture binary
  `cmd/tasks-fixture`, and the tables from section 3.
- Everything sits behind an off-by-default flag `APP_BUILDER_FIXTURE_ENABLED`, on a preview or labs fixture deployment
  only. Production stays HOLD.
- The owner is the mctl-telegram maintainers, confirmed by #416, which owns Workspace persistence and web, and #393, which
  owns architecture.

**Seams and decisions.**

| Owner | Decision needed before execution |
|---|---|
| #416 | Is the app store a precursor of Workspace persistence, or fixture-only and deleted afterwards? |
| #393 | Is mctl-telegram the right host, or must the store be mctl-api principal-scoped? |
| mctl-telegram#1048 | Is a single config-pinned fixture URL acceptable outside the catalog enum (`state.go:26-31`) without becoming a BYO-URL feature? |
| #396 | Component vocabulary only. Not a dependency. |

**Fixture server.**

- Streamable HTTP MCP that serves `list_tasks` and `list_users` over a seeded synthetic dataset.
- An admin endpoint authenticated with a separate credential applies the scripted next-day change.
- OAuth from a test issuer pinned like `ServerConfig`.
- Reachable only on the cluster's fixture namespace hostname. That hostname must be public-DNS to satisfy netsafe; this
  is an open question.

**Flow under test.**

1. Sign in.
2. Connect the fixture.
3. Free-form create prompt.
4. One real model call, with at most one repair call when validation fails.
5. Validate.
6. Preview and confirm "open".
7. Save as v1.
8. Verify against the oracle.
9. Edit with AI (real model call), with the declined due-date sort.
10. Apply v2, and run the two-tab conflict test.
11. Cancel test.
12. Log out.
13. Next day: fresh login.
14. Reopen v2, apply the priority filter.
15. Scripted source change, then Refresh, then compare with the oracle.
16. Revoke the grant, then Refresh, which returns `reauth_required`.
17. Swap the schema, then Refresh, which returns `schema_drift`.
18. Account B tries to read account A's app, which returns 404.

**Model budget.**

| Limit | Value |
|---|---|
| Output tokens per call | at most 4000, through `MaxOutputTokens` |
| Calls per create or edit attempt | at most 2 (one generation plus one repair) |
| Calls per fixture run | at most 40 |
| Spend | at most 20 USD hard cap, computed with `Prices.Cost` |

Any unknown cost counts as reaching the cap. Each call is recorded in the usage ledger under a fixture `work_item_id`
with `stage=create|edit`. The provider and model are chosen in the execution GO.

**Recorded outputs.** Every real candidate is saved, redacted of secrets, as `testdata/recorded/*.json`. Replay tests
validate those files deterministically. They are regression evidence, not the functional proof.

**Trace.** Each operation gets a correlation id that is propagated to fixture-server access logs, and each record
carries `builder_model_calls`. Zero model calls is shown by joining operation traces with the usage ledger
(`Summary` by `work_item_id`), with failures included.

**Stop conditions.** The run stops on any of these:

- a token in the browser, model, log or bundle;
- a binding persisted from an annotation or description;
- a non-zero Builder model call on reopen, filter or refresh;
- a cross-account read;
- a scope widening on edit;
- a cap reached before the first useful app;
- a server-specific adapter or prompt needed to pass.

### 6. Blind external pilot (separate, later GO)

The protocol stays as before:

- one external developer brings a previously unseen server;
- standard delegated OAuth;
- an explicit operation allowlist, never inferred from annotations;
- no adapter, template or server-specific prompt;
- an independently authorized source change.

OpenProject #431 and Libertex are optional known compatibility evidence, never the blind criterion. Pilot blockers:

- generic OAuth client registration for an unknown authorization server (CIMD/DCR, beyond the pinned issuer);
- MCTL-principal account binding;
- per-account credential custody and revocation UI;
- quotas and egress per source;
- sanitized telemetry and privacy terms;
- a security sign-off.

### 7. Metrics, estimates and recommendation (stated in the report)

**Metrics.** As defined in requirements.md, plus Edit Success. Edit Success counts correct applied revisions, declined
requests and failed attempts, and the cost of each.

**Web fixture estimate: 28-42 engineer-days.**

| Work item | Engineer-days |
|---|---|
| Fixture server and test issuer | 2-3 |
| Non-catalog fixture connection with outputSchema capture and pin | 3-4 |
| Generic definition schema and validator | 3-5 |
| Generator and bounded model client wiring | 3-4 |
| Versioned store, Apply, Cancel, restore and conflict | 3-5 (the incremental cost of versioning and Edit) |
| Edit with AI candidate and preview UI | 2-3 |
| Web renderer (metric, filter, table, line chart) under CSP | 4-6 |
| Telemetry and ledger join | 2-3 |
| Browser end-to-end and security tests | 4-6 |
| Evidence report | 1-2 |

Model spend is at most 20 USD. Runtime spend is negligible on existing services.

**Incremental blind pilot estimate: 24-38 engineer-days,** on top of the fixture. Its dependencies are #1048, #393 and
#416.

| Work item | Engineer-days |
|---|---|
| Generic OAuth registration for unknown authorization servers | 5-8 |
| Allowlist confirmation UI | 3-4 |
| Principal binding and credential custody | 4-6 |
| Quotas and egress | 2-3 |
| Telemetry sanitization and terms | 2-3 |
| Threat model and security review | 3-5 |
| Pilot operations and next-day protocol | 3-5 |
| Interviews (#428 cohort) | 2-4 |

Support is about 2-4 hours per developer. Model spend for the pilot is at most 20 USD per developer, under the same
ceilings.

**Recommendation for the next decision (fixture only): GO.** It takes effect once three entry conditions are met:

- (a) #416 and #393 confirm the host and store;
- (b) #1048 accepts the fixture-only pinned URL;
- (c) the owner approves the model budget above.

If any of these is refused, the recommendation becomes REVISE with the named blocker. The blind pilot is DEFER until the
fixture evidence exists. The product verdict stays `proposed`, with no leading option.

### 8. Reference model `docs/spikes/mcp-app-builder/` (subordinate unit test)

Stdlib Python, run with `python3 -I`, with no network and no model.

**Fixtures.**

- `tools.json`: tasks tools, a drifted variant, a no-outputSchema variant, and a write tool annotated `readOnlyHint`.
- `pages/`: pages with a null assignee, a markup title, a malformed item and a cursor loop.
- `principals.json`
- `oracle.json`
- `recorded/create_v1.json` and `recorded/edit_v2.json`: hand-written stand-ins in the recorded-output format, marked as
  synthetic, not as real model output.
- `libertex_schema_example.json` with case oracles.

**`model.py` functions.**

- `validate_url` (with an injected resolver)
- `derive_bindings` (the deterministic baseline, variant D)
- `validate_definition`
- `check_revision_invariants`
- `Store` (with `apply(candidate, expected_version)`, `cancel` and `restore`)
- `refresh` (with `builder_model_calls` and trace records)
- `render_text`

### 9. Roadmap and index

- `roadmap/spikes/mcp-app-builder.yaml`: lifecycle `proposed`, issue #430, the five outcomes, `evidence.report`, and no
  `decision` block.
- An AGENTS.md "Spikes" entry.
- `workflow-tests.yml`: path filters and a unittest step.

## Alternatives

- **Offline model only (the previous proposal).** Rejected by the owner: it proves no working app. It is kept as a
  subordinate unit test.
- **Widen `tg-dashboard/v1` into the builder.** Dropped. Its tool and action enums are Telegram-specific
  (`schema.json:72`), its store has no versions, and widening it would broaden an existing PoC, which #430 forbids. Its
  validator pattern is reused instead.
- **Host the fixture in mctl-api or mctl-web.** mctl-web has no session or MCP client. mctl-api has the principal store
  and the ledger, but no web UI, MCP client or egress package for this purpose. It would need more new code, and it
  stays the likely home for pilot principal binding. This choice is recorded as a #393 decision.
- **A2UI runtime as the carrier.** Dropped. No runtime exists, and A2UI cannot express authorization, drift, version or
  provenance. Only its vocabulary is kept.
- **Lenient sample inference when outputSchema is absent.** Dropped as a default (P2). It is assessed as a gated mode and
  deferred, with the reasons above.
- **Prototype on projects.mctl.ai or argocd.mctl.ai.** Dropped. Both use Cloudflare Access JWT and serve real data.

## Platform impact

- **Migrations and changes for this proposal:** none. It adds documentation, a roadmap YAML, an offline test suite and a
  CI step in `mctlhq/.github`.
- **The future fixture, described here, not authorized:** an additive flagged package and three new tables in
  mctl-telegram on a non-production deployment. `dashboard_templates` and Telegram Workspace are untouched. Rollback for
  that execution is flag off plus dropping the tables.
- **Backward compatibility:** the SpikeDefinition must pass `roadmap/scripts/validate.py` and
  `roadmap/tests/test_validate_spike.py`.
- **Resource impact:** one extra unittest step, a few seconds.

**Risks and mitigations.**

| Risk | Mitigation |
|---|---|
| The runbook is read as approval. | Every section states "future execution, separate GO", and the YAML stays `proposed`. |
| The trace goes stale (mctl-telegram moved to `844e1de` in one day). | Re-verify at merge with the SHAs refreshed. |
| Hand-written recorded candidates are mistaken for model evidence. | They are labelled synthetic, and the report forbids citing them as functional proof. |
| The estimates are optimistic. | Ranges are given, and the fixture stop conditions include hitting the cap. |
| Competitor facts cannot be checked offline. | Rows are marked unverified, with no dates or prices. |
| Libertex rights are unknown. | Schema-level synthetic values only. |
