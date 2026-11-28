# Design: issue-430-spike-product-mctl-mcp-app-builder-gener

## Current state

### This repository (`mctlhq/.github` @ `233dc60548ae628b3a9a6804d15fd85dd90adf48`)

- Spike conventions: a report `docs/spikes/<name>.md`, an optional offline reference model
  (`docs/spikes/finance-assistant/model.py` plus `fixtures/` and `tests/`, stdlib only, "No network, no model calls,
  synthetic data only"), a `SpikeDefinition` in `roadmap/spikes/<name>.yaml` validated against
  `roadmap/schemas/spike-definition.schema.json`, and an AGENTS.md "Spikes" entry. The schema's lifecycle enum is
  `proposed|parked|active|decided|archived`. `decided` requires `decision`, and `decision` is forbidden in any other
  lifecycle (schema lines 114-125). Reference-model tests run in `.github/workflows/workflow-tests.yml`, which lists
  path filters (lines 26 and 46) and runs `python3 -I -m unittest discover -s docs/spikes/finance-assistant/tests -v`
  (line 71).
- Related MCP Apps work already in this repo: `roadmap/spikes/tg-mcp-app-live-validation.yaml` (parked, host matrix,
  mctl-telegram#650) and `docs/spikes/agent-ui-ag-ui.md` (MCP Apps is tool-supplied UI inside the host).
- `.github/ISSUE_TEMPLATE/spike.yml`: title `spike: `, labels `spike:scout`, `agents:intake`, body block
  `Source / Question / Outcomes / Lifecycle / Related / Why mctl`. #430 does not conform (see Open questions in
  requirements.md).

### Trace: "Show open tasks with a filter by assignee", remote URL to next-day reopen

Pinned sources (shallow clones of main, read-only, outside the proposal dir): mctl-telegram `13fd2333a041c3a0`
(deployed image is `0.151.0`, so main can be ahead of production), mctl-api `2ac976af29ae7169`, mctl-portal
`504adbf8715439d8`, mctl-web `57738cb4e778dee6`.

| # | Step | Status | Evidence |
|---|------|--------|----------|
| 1 | Developer signs in to MCTL on the web | reuse candidate | mctl-api `internal/principals/link.go:456` `ResolveCustomer` (ZITADEL identity to principal), `store.go:59` `Principal`. mctl-web is a Nuxt marketing site (`nuxt.config.ts`, `app/`) with no end-user app session. mctl-portal is Backstage. |
| 2 | Enter an arbitrary remote MCP URL | missing | PA servers are a closed enum: mctl-telegram `internal/pa/connection/state.go:26-31` (`ServerTG`, `ServerAlice`), `internal/pa/linking/flags.go:17-19`. ADR 0011 `docs/adr/0011-personal-assistant.md:30`: "Custom servers by URL stay with #1048". |
| 3 | SSRF / private IP / redirect / DNS-rebinding checks | reuse candidate, test-confirmed | mctl-telegram `internal/netsafe/netsafe.go:112` `PublicAddr`, `:137` dial-time `controlPublic` (checks the connected address, which covers rebinding), `:224` `ReadLimited`. `internal/pa/egress/egress.go:95-104`: only `PurposeDiscovery` follows redirects (max 2 hops, `:89`); MCP purpose is https, single host, no redirects. Tests in `netsafe_test.go` and `egress_test.go`. mctl-api has its own `internal/netsafe/netsafe.go:95`. |
| 4 | Discover the server's auth surface; fail closed on unsupported auth | reuse candidate, test-confirmed | mctl-telegram `internal/mcpprobe/oauthprobe.go:29` `probeOAuth` (protected-resource metadata `:64`, AS metadata `:101`, `WWW-Authenticate` challenge `:148`, unauthenticated only), CLI `cmd/mcpprobe`. Report type carries no token by construction (`internal/mcpprobe/doc.go`). |
| 5 | Delegated OAuth (PKCE S256, RFC 8707 resource, RFC 9207 iss, pinned issuer) | reuse candidate, test-confirmed, catalog-only | `internal/pa/linking/linking.go:157-185` `ServerConfig` (one pinned issuer, exact redirect `/pa/oauth/callback/<server>`), `:483` `authorizationURL`, `:550` `Callback`. `metadata.go:49` `ParseASMetadata` refuses an issuer mismatch. Linking is bound to Telegram `initData` (Mini App), not to a web session, and client registration is per catalog server (CIMD/DCR, ADR 0011). |
| 6 | Server-side token custody; never in iframe, model or bundle | reuse candidate | `internal/pa/connection/secret.go`, `kek.go` (encrypted at rest). `internal/pa/connector/mcpclient.go:17-23`: the bearer is "opened server-side for this one call; never logged and never returned". |
| 7 | `tools/list` with pagination and schema capture | code-confirmed, catalog-only | `mcpclient.go:45-50` (bounded `maxListPages`), `mcpclient.go:86` `NewEndpoint` (https, default port, exact host). The schema pin `internal/pa/catalog/pin.go:134-147` is committed per catalog server. `internal/pa/catalog/doc.go:36-38`: "A tool's title, outputSchema and _meta are not [compared]". outputSchema, which a Builder needs for typed bindings, is not captured today. |
| 8 | Tool descriptions and annotations treated as untrusted | code-confirmed, test-confirmed | `internal/pa/catalog/doc.go:25-35`: a changed schema/description/annotation denies the tool, and the model sees catalog-authored descriptions only (server text is hashed). Counter-example: `internal/mcpprobe/doc.go` guards its one call with the read-only annotation. That is acceptable for a probe, not as Builder authorization. |
| 9 | Generate UI definition from prompt (open predicate, row mapping, assignee filter) | missing | No generator exists. The closest model-facing path is `save_dashboard_template` (mctl-telegram `internal/mcp/dashboard_tools.go:74`, `docs/reports/telegram-dashboard.md`), where the model authors a `tg-dashboard/v1` document for Telegram tools only. |
| 10 | Validate definition: typed bindings, read allowlist, bounded args | reuse candidate (pattern), test-confirmed | `internal/dashboard/schema.json:66-84`: `dataSource.tool` is an enum of six Telegram read tools. `:86-104`: `filter{field,op,value}`, `op` in `eq,neq,in,gt,contains`. `internal/dashboard/validate.go:184` refuses a non-allowlisted tool, `:205` a non-allowlisted action, `:215` an argument outside the allowlist. Tests in `validate_test.go`. The allowlist is hard-coded per server, not derived per connection from a declared outputSchema. |
| 11 | Persist definition under the developer's MCTL account | missing | `internal/db/db.go:1195-1207` `dashboard_templates(user_id REFERENCES users(id), template_id, body)` is keyed to the mctl-telegram account, at most 20 per account. mctl-api has no UI-definition or saved-view store (grep of `internal/` for dashboard/saved-view hits only `mcp/stats.go`, `agent_receipt_gate.go`, `server.go`, `zitadelhook`). |
| 12 | Render with a fixed trusted renderer | reuse candidate (MCP Apps), missing (web, A2UI) | MCP Apps: mctl-telegram `internal/mcpui/workspace.go` (versioned `ui://mctl-telegram/workspace-*.html`, `text/html;profile=mcp-app`), mctl-api `internal/mcp/stats.go:44-45` `ui://mctl-stats/view-3.html`, `:134` `_meta.ui.resourceUri`. `docs/reports/telegram-dashboard.md:22`: "The real A2UI renderer is not embedded", using an in-document renderer over a fixed component catalog with a CSP that allows no origin. There is no web renderer and no A2UI runtime. |
| 13 | Verify against the source | missing | No verification or correction capture exists anywhere. This is a protocol item (see Proposed solution). |
| 14 | Next-day reopen, filter, refresh with zero Builder model calls | reuse candidate (pattern) | `telegram-dashboard.md`: the App polls at `refreshIntervalSec` (15-300 s) by calling tools through the host, and no model is involved in rendering. No per-call `model_calls` telemetry exists. mctl-api has a usage ledger (`internal/usage`, `mctl_get_usage_summary`) that could serve as the correlated-zero source. |
| 15 | Revocation and expiry fail safely; reauth | reuse candidate, test-confirmed | `internal/pa/cancel_on_revoke_test.go`, `internal/pa/connection/expiry_test.go`, `refresh_test.go`, `linking.go:924` `ExpireStale`. |
| 16 | Schema drift fails safely | reuse candidate, test-confirmed (input schema only) | `internal/pa/catalog/pin.go` `Observe` denies a changed tool (`pin_test.go`). Output-schema drift is not detected (row 7). |
| 17 | Cross-account / namespace collision | reuse candidate | `internal/pa/connector/mcpclient.go:81-85` documents gateway tool-name prefixing (`tg_list_dialogs`) breaking pins. Identity comes from the job row, never from the request (ADR 0011). `dashboard_templates` primary key `(user_id, template_id)`. |
| 18 | Host-side App tool allowlist (iframe call vs model call) | gap (host-dependent) | `docs/plans/telegram-workspace.md`, Shared connector authorization: "MCP supplies no trusted signal identifying an iframe call versus a model call"; the host must enforce App visibility. |

Conclusion of the trace: MCTL has strong reusable security primitives: egress/netsafe, the OAuth linking flow, the
schema pin, the template validator pattern, versioned MCP App resources and revocation tests. It has no generic
BYO-URL connector, no outputSchema capture, no principal-scoped UI store, no web renderer, no A2UI runtime, no
generator and no zero-model-call telemetry. Each missing item belongs to an existing owner: #1048 (connectors), #416
(Workspace persistence and web), #396 (A2UI renderer), #393 (architecture), #376 (host matrix). A pilot GO today would
fund those owners' work through the back door.

### Deployed state checked

- `mctl_get_service_status(labs, projects-mcp)`: Synced/Healthy, image `0.1.16`, host `projects.mctl.ai`.
  `services/labs/projects-mcp/values.yaml`: `ACCESS_TEAM_DOMAIN: mbank`, `ACCESS_AUD`, `GRANTS_FILE`, so auth is Cloudflare
  Access, not MCP OAuth. `catalog-info.yaml` "customers ask about their own product's documentation and status" means real
  customer data. Not usable as a synthetic source.
- `mctl_get_service_status(labs, argocd-mcp)`: Synced/Healthy, image `0.9.1-portal.2` (source `mashkovd/mcp-for-argocd`, a
  personal fork, so license review is needed before reuse), host `argocd.mctl.ai`. `values.yaml`: `MCP_READ_ONLY: "true"`,
  `MCP_AUTH_ISSUER: https://mbank.cloudflareaccess.com`, `MCP_AUTH_TOKEN_HEADER: cf-access-jwt-assertion`, backend
  `argocd-server.argocd.svc`. Live cluster data, not synthetic.
- `mctl_get_service_status(labs, mctl-telegram)`: Synced/Healthy, image `0.151.0`, host `tg.mctl.ai`, has database.
  `services/labs/mctl-telegram/values.yaml:93-94`: `MCP_APPS_ENABLED: "true"`, `MCP_APPS_WORKSPACE_ONLY: "true"`. No `PA_SERVER_*`
  flags in that file (PA linking not enabled in this service's values; `services/labs/agent-worker-pa-preview` exists and was
  not inspected).
- Not observed: whether the deployed `0.151.0` matches the cloned main for the cited files, the live MCP Apps rendering
  result (owned by mctl-telegram#650), the Cloudflare Portal configuration (#396), and the Libertex beta endpoint (no
  external calls authorized). These are recorded as unobserved, not as absent.

## Proposed solution

Deliver research artifacts only, in this repository, following the finance-assistant spike layout.

### 1. Spike report `docs/spikes/mcp-app-builder.md`

Sections:
1. Scope and authorization boundary (one Investigator run, synthetic only, HOLD gates preserved).
2. Code trace: the table above, re-verified at merge time with the SHAs refreshed.
3. Semantics first, side by side (below).
4. Variant comparison A/B/C/D against those semantics.
5. Competitor and reuse map, every row marked `unverified` with its URL. It distinguishes scaffolding (ext-apps
   add-app-to-server skill, FastMCP/Prefab), template gateway (MCPG), general app generators (MCPJam, Widgetry,
   Charming, Power Apps) and arbitrary-MCP overlay (OpenMCP). It makes no uniqueness or license claim.
6. Trust boundaries and fail-closed rules.
7. Fixture protocol, blind pilot protocol and metric definitions.
8. Effort and cost estimates.
9. Recommendation, next approval scope and stop conditions.

### 2. Semantics shown side by side (synthetic)

Synthetic fixture tool `list_tasks` (declared by the fixture server, not by any real system):

```
inputSchema:  {status?: enum[todo,in_progress,done,cancelled], assignee_id?: string, cursor?: string, limit?: int 1..100}
outputSchema: {items: [{id: string, title: string, status: enum[todo,in_progress,done,cancelled],
                        assignee: {id: string, display_name: string} | null, updated_at: string(date-time)}],
               next_cursor: string | null}
list_users:   outputSchema {items: [{id, display_name}], next_cursor}
```

Sample response page (synthetic): `{"items":[{"id":"T-1","title":"Draft fixture","status":"todo","assignee":{"id":"u-ana","display_name":"Ana"},"updated_at":"2026-11-27T09:00:00Z"}, ...],"next_cursor":"c2"}`

Persisted screen definition (non-normative, `mctl.app-builder.view/v0`, the reference model's own format):

```
{ "schema": "mctl.app-builder.view/v0", "id": "open-tasks-by-assignee", "owner": "<principal id>",
  "source": {"id": "src_fixture_tasks", "url_hash": "sha256:...", "issuer": "<pinned>", "grant_ref": "<opaque>"},
  "bindings": [{
     "id": "tasks", "tool": {"source": "src_fixture_tasks", "name": "list_tasks",
                             "input_schema_sha256": "...", "output_schema_sha256": "..."},
     "args": {"limit": 50}, "paginate": {"cursor_arg": "cursor", "next": "$.next_cursor", "max_pages": 10},
     "rows": "$.items[*]",
     "predicate": {"field": "status", "op": "in", "value": ["todo", "in_progress"],
                   "provenance": "enum:status; 'open' := not in {done,cancelled}; user-confirmed"},
     "columns": [{"key":"id","path":"$.id","type":"string"}, {"key":"title","path":"$.title","type":"string"},
                 {"key":"status","path":"$.status","type":"enum"},
                 {"key":"assignee","path":"$.assignee.display_name","type":"string","nullable":true,"null_label":"Unassigned"}],
     "filters": [{"id":"assignee","column":"assignee","op":"eq","options_from":{"tool":"list_users","path":"$.items[*].display_name"},
                  "pushdown": {"arg":"assignee_id","path":"$.assignee.id"}}] }],
  "components": [{"type":"metric","label":"Open tasks","value":"count(tasks)"},
                 {"type":"filter","ref":"assignee"},{"type":"table","binding":"tasks"}],
  "refresh": {"mode":"manual|interval","interval_sec":60,"model":"none"},
  "authz": {"revalidate":"every_call","on_revoked":"reauth_required","on_schema_drift":"refuse"} }
```

The semantics the report must explain:
- **Open-task predicate.** "Open" is not a field. It maps to a declared enum subset only after the user confirms the
  mapping. If the schema had only free-text `status`, or `state` plus `closed_at`, the result is `ambiguous` with
  candidates, and nothing is persisted.
- **Row mapping and assignee.** Paths resolve against `outputSchema` only. `assignee` is nullable, so null shows as
  "Unassigned" and is never dropped. If there is no outputSchema, the binding is rejected (`no_output_schema`). A
  sample-inferred mode is a separately gated, lower-confidence option, not the default.
- **Pagination.** Pages are followed to `max_pages`. Hitting the bound marks the result `incomplete`, never a
  silently short list. This mirrors `folder_scan.complete=false` in `telegram-dashboard.md`.
- **Filter.** Client-side `eq` over fetched rows. Pushdown to `assignee_id` is used only when the input schema declares
  it. Pushdown and client results must agree in the fixture oracle.
- **Deterministic refresh.** Refresh replays the recorded bindings, with `model: none`.
- **Identity, version and authorization.** Every tool reference is (source id, tool name, schema hashes). Authorization
  is revalidated per call against the grant, never against annotations.
- **Unsafe or unsupported bindings, rejected at validation.** These are: write or unknown tools, tools off the
  connection's read allowlist, args outside the input schema, unbounded `limit`, expressions beyond the fixed path
  grammar, and any HTML or script component.

Format comparison after semantics:
- A2UI can carry `components` and data references but not the authorization, pagination, drift and provenance fields.
  Those stay in an envelope.
- An MCP Apps HTML bundle is a delivery vehicle for a fixed renderer that interprets the definition. It is not a place
  for per-app generated code. This follows the existing CSP-locked pattern in mctl-telegram and Stats.
- A custom JSON envelope with an A2UI-compatible component subset is the recommended carrier. Export (A) then ships
  the same fixed renderer plus the definition. A hosted overlay (B) would serve the same renderer as a versioned
  `ui://` resource, gated on #396 feasibility.

### 3. Reference model `docs/spikes/mcp-app-builder/`

Stdlib Python, run with `python3 -I`, with no network and no model:
- `fixtures/tools.json` (synthetic `list_tasks`, `list_users`, plus drifted and no-outputSchema variants),
  `fixtures/pages/*.json` (three pages, including null assignee, a markup-bearing title and a malformed item),
  `fixtures/oracle.json` (expected open count, rows and per-assignee results),
  `fixtures/principals.json` (two principals, one revoked grant).
  Also `fixtures/libertex_schema_example.json`: schema-level only, synthetic values for `search_instruments` and
  `get_current_quotes` (pagination `items/total/limit/offset/has_more`, nullable fields, timestamp and
  `is_market_open`), marked unverified.
- `model.py`:
  - `validate_url`: https only, refuses private, loopback, link-local and metadata addresses, and checks the
    resolve-then-connect address against an injected resolver.
  - `derive_bindings(intent, tools)`: a deterministic baseline (variant D). It returns a definition or `ambiguous` or
    `rejected` with reasons.
  - `validate_definition`.
  - `refresh(definition, principal, transport)`: fixture transport, `model_calls` counter, trace records with
    correlation id.
  - `render_text`: escaped plain-text table for tests.
- `tests/test_app_builder.py`: one test per acceptance criterion (see tasks.md Tests).

The model does not implement an LLM generator. Variant D's agent-assisted half is described in the report as a
measurement protocol: the same definition format, generated by a model, then scored against the oracle.

### 4. Pilot and fixture protocols (in the report)

- **Controlled synthetic fixture (next approval, if granted).** A fixture MCP server with known oracle, synthetic data
  only, standard OAuth from a test issuer. The run measures generation, validation, persistence, render, verification,
  next-day reopen/filter/refresh after a scripted source change, revocation, drift, cross-account read and
  SSRF/rebinding.
- **Blind closed pilot (a later, separate approval).** One external developer brings a previously unseen server. No
  prebuilt adapter, template or server-specific prompt. A bounded read-only dataset and an explicit operation
  allowlist. OpenProject #431 and Libertex are optional known compatibility evidence, never the blind criterion.
- **Metrics.**
  - Time to First Useful App: from URL submission to the user confirming the result against the source.
  - Semantic Accuracy: expected vs actual per value, relationship and filter result, with manual corrections counted.
  - Cost per Useful App: all model calls including failed attempts and regenerations, plus runtime per refresh and
    storage.
  - Next-Day Return: technical reopen success is recorded separately from voluntary return for a real task.
  - Zero Builder-side model calls is proven by correlated traces (correlation id per reopen, filter and refresh,
    including failures) joined with the usage ledger. Upstream model use is excluded and never reported as zero.

### 5. Estimates and recommendation (to be stated in the report)

- **Fixture effort.** About 8-12 engineer-days if reusing the egress/netsafe, linking and validator patterns. The
  dominant costs are a principal-scoped definition store and a web renderer, both owned elsewhere. Model cost is
  generation only, estimated at tens of calls, under 5 USD. Runtime is negligible on existing services.
- **Pilot effort.** About 15-25 additional engineer-days, gated on a generic connector (#1048) and the web surface
  (#416). Support time per pilot developer is roughly 2-4 hours.
- **Recommendation: REVISE.** Do not approve the closed pilot yet. Next approval scope: (a) the fixture only, (b) after
  #416/#393 name the web surface and store owner, and (c) after #1048 states whether a BYO-URL read-only carve-out is
  allowed.
- **Stop conditions.** Any upstream token reaching a browser, model or bundle. Any binding persisted from annotations
  or a sample instead of a declared schema. Any non-zero Builder model call on reopen or refresh. A cross-account read.
  Needing a server-specific adapter to pass the fixture.
- **Product verdict.** EXPORT_FIRST is the leading hypothesis because it avoids credential custody. It stays
  `proposed` until fixture and interview evidence exist.

### 6. Roadmap and index

- `roadmap/spikes/mcp-app-builder.yaml`: `SpikeDefinition`, lifecycle `proposed`, issue mctlhq/.github#430, outcomes
  `EXPORT_FIRST, HOSTED_OVERLAY, REUSE_EXISTING, WORKSPACE_ONLY, DEFER`, `evidence.report`, `execution.devloop: true`.
  No `decision` block.
- AGENTS.md "Spikes": one entry.
- `.github/workflows/workflow-tests.yml`: path filters and a unittest step for the new tests.

## Alternatives

- **Extend mctl-telegram's `tg-dashboard/v1` directly into a generic builder.** Dropped. Its tool and action allowlists
  are Telegram enums in the schema (`schema.json:72-80`), persistence is keyed to Telegram accounts, and #416 owns the
  generic Workspace. Widening it would broaden an existing PoC's scope, which #430 forbids. Its validation pattern is
  reused instead.
- **A2UI as the persisted format.** Dropped as the primary carrier. It does not express authorization revalidation,
  pagination bounds, schema hashes or provenance, and no A2UI runtime exists in MCTL (`telegram-dashboard.md:22`). It
  is kept as the component vocabulary inside the envelope, pending #396.
- **Prototype against projects.mctl.ai or argocd.mctl.ai.** Dropped. Both use Cloudflare Access JWT, not delegated MCP
  OAuth, and serve real data. That violates "synthetic data only" and would not exercise the OAuth path the pilot needs.
- **Write only a prose report without a model.** Dropped. The binding, drift and zero-model-call claims would be
  unverifiable, and the repo convention (finance-assistant, automation-control-plane) is a runnable model.

## Platform impact

- Migrations: none. No service, schema, database, flag or deployment changes. The only additions are documentation, a
  roadmap YAML and an offline test suite in `mctlhq/.github`.
- Backward compatibility: the new SpikeDefinition must validate with the existing `roadmap/scripts/validate.py`. The
  CI change adds a path filter and one test step.
- Resource impact: one extra unittest step in `workflow-tests.yml`, a few seconds.
- Risks and mitigations:
  - The report is read as approval to build. Mitigation: the report header and the YAML state lifecycle `proposed`,
    and the next-approval scope is explicit.
  - Code evidence goes stale as mctl-telegram moves. Mitigation: SHAs are pinned, and a task re-verifies them at
    merge.
  - Competitor facts can't be checked offline. Mitigation: every row is marked unverified, with no dates or prices
    asserted.
  - The reference model could be mistaken for a normative schema. Mitigation: the docstring and the format name `v0`
    say "non-normative".
  - Libertex rights are unknown. Mitigation: schema-level synthetic values only, with no real symbols or quotes.
