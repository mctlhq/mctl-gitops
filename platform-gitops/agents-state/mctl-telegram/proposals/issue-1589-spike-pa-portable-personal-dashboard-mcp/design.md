# Design: issue-1589-spike-pa-portable-personal-dashboard-mcp

## Current state

What exists in the clone, by building block. None of it is combined today.

- **Mini App identity.** `internal/pa/linking/initdata.go` `VerifyInitData(raw, botToken, now)` implements the Bot API rules: raw string only (never `initDataUnsafe`), duplicate keys rejected, `secret = HMAC("WebAppData", botToken)`, `auth_date` no older than `initDataMaxAge` (5 min) with 30 s skew, 4 KiB cap, errors that never echo input. It returns `InitData{UserID, FirstName, Username, StartParam, AuthDate}`.
- **The only PA Mini App page** is the linking app: `internal/pa/linking/http.go` mounts `AppPath=/pa/link/app`, `BeginPath`, `CompletePath`, `CallbackPath=/pa/oauth/callback/{server}`, `HandoffPath`. `pageHeaders` sets `no-store`, `no-referrer`, `nosniff`, COOP `same-origin`, and CSP `default-src 'none'; connect-src 'self'; frame-ancestors <x>` with per-response nonces; `serveApp` allows `frame-ancestors https://web.telegram.org`. The bot opens it via `output.Sender.SendWebApp` (`internal/pa/output/sender.go`, `WebAppURL` = `PA_APP_URL`), the single URL-bearing button the PA bot may send. ADR `docs/adr/0011-personal-assistant.md` records the two-`initData`-check linking design and rejects browser cookies as identity.
- **PA principal and connectors.** `internal/pa/connection/state.go` `Connection{ID, Principal int64, Server, State, AccountID, GrantedScope, RequestedScope, ...}`; tokens are sealed under a Vault-transit KEK (`connection/kek.go`, `PA_KEK_MODE=transit`). `internal/db/pa_linking.go` stores single-use link rows keyed by `Principal`. The principal is the Telegram user id.
- **PA run-loop jobs** (`internal/pa/jobs/jobs.go`): app-level jobs enqueued in the webhook dedup transaction, budget reserved at claim against the platform daily cap. These are not MCP Tasks.
- **MCP Apps.** `internal/mcpui/app.go` hand-writes SEP-1865 metadata: `ExtensionID="io.modelcontextprotocol/ui"`, `MIMEType="text/html;profile=mcp-app"`, empty CSP domain lists in `uiResourceMeta()`. Resources: triage (`ui://mctl-telegram/triage`), dashboard (`ui://mctl-telegram/dashboard`, `dashboard.html`), workspace (`workspace-3.html` plus two back-compat URIs), audience. Each document is one embedded HTML file guarded by a content-hash test. `internal/mcp/server.go` registers them behind `MCP_APPS_ENABLED` / `MCP_APPS_WORKSPACE_ONLY`, links tools with `addToolUITo`, serves them in `handleReadAppResource`, and declares `WithResourceCapabilities(false, false)` (no resource subscribe, no list-changed).
- **Telegram tile dashboard** (`internal/dashboard`): `tg-dashboard/v1` templates restricted to `ReadTools` and the `WriteActions` `mark_read` / `save_draft`. It is a Telegram-account dashboard, not a PA dashboard. No PA dashboard exists in this repository.
- **Restricted tool profiles** (`internal/toolprofile/toolprofile.go`): server-side allowlists stamped into OAuth access tokens as claim `prf` and intersected with scopes in `internal/mcp`. A profile can only hide tools.
- **Events.** `internal/events` publishes reference-only `mctl.events/v1` envelopes (`envelope.go`, `SpecVersion`, `DefaultStream="mctl:events:telegram"`) from a DB outbox via `relay.go` to platform Valkey. It is a server-to-platform stream, not a client-facing MCP notification channel.
- **MCP SDK.** `go.mod` pins `github.com/mark3labs/mcp-go v1.4.0`. `docs/reports/mcp-apps-spike.md` section 5 states v1.0.0 already had task primitives (`mcp/tasks.go`, `server/task_*.go`) but none are wired. Whether v1.4.0 supports current Tasks wire methods and resource subscriptions over Streamable HTTP was not verified here (module cache absent in this environment).
- **Prior reports.** `docs/reports/mcp-apps-spike.md` (host matrix: only the in-process `mcpprobe` row measured; Claude and ChatGPT "not measured here", owned by #650). `docs/reports/telegram-widgets-spike.md` (#1486, native inline widgets, separate surface). `docs/platforms/compatibility.md` (Claude hosted connector `works` against tg.mctl.ai OAuth as of 2026-11-22).

Deployed state checked:

- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram/values.yaml` (read, not edited): `strategy.type: Recreate`, comment states `replicaCount` 1; `PUBLIC_BASE_URL` / `OAUTH_ISSUER_URL` `https://tg.mctl.ai`; `MCP_APPS_ENABLED: "true"` with `MCP_APPS_WORKSPACE_ONLY: "true"`; `PA_ENABLED: "true"`, `PA_KEK_MODE: transit`, `PA_WEBHOOK_URL: https://tg.mctl.ai/pa/bot/webhook`, `PA_EXTERNAL_TOOLS_ENABLED`, `PA_WRITES_ENABLED`, `PA_SERVER_ALICE_ENABLED` all `"true"`; PA budget `PA_BUDGET_USD_JOB 0.25 / DAY 20 / MONTH 200`; `EVENTS_VALKEY_URL` set to the platform-events Valkey; `ALLOWED_ORIGINS` includes tg.mctl.ai, chatgpt.com, claude.ai and others; `OAUTH_PREREGISTERED_CLIENTS` holds `pa-prod` with redirect `https://tg.mctl.ai/pa/oauth/callback/tg`.
- `$MCTL_GITOPS_ROOT/services/labs/` listing: `mctl-telegram`, `mctl-telegram-preview`, `agent-worker-pa`, `agent-worker-pa-preview` exist. The preview service was not read in detail.
- mctl MCP tools (`mctl_get_service_status`, logs) were not called; runtime health and the PA bot's current Mini App menu configuration were not observed. Not observed is recorded as unknown, not absent.

## Proposed solution

The spike has two phases. Phase A is documentation only and is mergeable on its own. Phase B is an evidence prototype that exists only behind a new flag defaulting to off, is exercised locally and in tests, and is never enabled in gitops by this work.

### Architecture

```
            Telegram client                 Browser               AI host (Claude)
         (Mini App WebView)                   |                         |
                 |                            |                         |
   +-------------v-------------+  +-----------v------------+            |
   | Web MCP App host page      |  | same host page         |            |
   | /apps/host?entry=telegram  |  | /apps/host?entry=web   |            |
   |  launch adapter: initData  |  |  launch adapter: OAuth |            |
   |  -> POST /apps/session     |  |  (existing tg.mctl.ai  |            |
   |  token in memory only      |  |   OAuth, prf=pa-dash)  |            |
   |  host bridge (postMessage) |  |  host bridge           |            |
   |   +--------------------+   |  |   +----------------+   |   native MCP Apps host
   |   | sandboxed iframe   |   |  |   | sandboxed iframe|  |   renders the SAME
   |   | ui://mctl-pa/      |<--+--+-->| same document  |   |   ui://mctl-pa/dashboard
   |   |   dashboard        |   |  |   +----------------+   |            |
   |   +--------------------+   |  +-----------+------------+            |
   +-------------+--------------+              |                         |
                 | Streamable HTTP MCP (/mcp), bearer = dashboard session or OAuth token
                 v                             v                         v
   +-----------------------------------------------------------------------------+
   | mctl-telegram /mcp  -- toolprofile "pa-dashboard" (4 tools only)            |
   |  pa_dashboard_summary  pa_dashboard_task_start  pa_dashboard_task_get       |
   |  pa_dashboard_events(after_cursor)                                          |
   |  principal = session subject, never an argument                             |
   |  notifications/tasks/status + notifications/resources/updated (if SDK ok)  |
   +------------------+---------------------------+-------------------------------+
                      | per-principal rows        | read-only
                      v                           v
           pa_dashboard_tasks, pa_dashboard_events   pa connection rows (state/scope only)
                      (Postgres, bounded, TTL)
```

### 1. One UI source

A new embedded document `internal/mcpui/pa_dashboard.html` served as `ui://mctl-pa/dashboard` (stable URI, `PADashboardVersion` constant, content-hash test, same pattern as `DashboardResource`). It talks only to its host over the SEP-1865 postMessage JSON-RPC bridge (`ui/initialize`, `tools/call`, host notifications) and opens no origin of its own: `uiResourceMeta()` stays with empty CSP domain lists. It contains no Telegram-specific code. Host differences are capability-detected from `ui/initialize` (for example Telegram theme params passed as host context, viewport, whether the host relays `notifications/tasks/status`) and degrade to polling `pa_dashboard_task_get` / `pa_dashboard_events`.

### 2. Reusable web MCP App host (not a Telegram renderer)

New package `internal/appshost` (flag `PA_DASHBOARD_SPIKE_ENABLED`, default false) serving `/apps/host`. It is a minimal SEP-1865 host: it fetches the `ui://` resource over MCP `resources/read`, renders it via `srcdoc` into `<iframe sandbox="allow-scripts">` (no `allow-same-origin`, so the App has an opaque origin and cannot read the host's memory, storage or token), and proxies the bridge's `tools/call` to `/mcp` with the session token it holds in a closure. It filters bridge messages by `event.source === iframe.contentWindow` and an allowlist of methods. Headers reuse the rules of `linking.pageHeaders` (factored or duplicated; the spike does not change `linking`), with `frame-ancestors https://web.telegram.org` for `entry=telegram` and `'none'` for `entry=web`.

Launch adapters are small, swappable modules of the host page:

- **Telegram adapter:** does not load `telegram-web-app.js`, because the CSP forbids third-party scripts. It reads `window.Telegram.WebApp` only if the Telegram client injected it, otherwise reads `tgWebAppData` from the URL fragment, and posts the raw `initData` to `POST /apps/session`. The fragment is cleared with `history.replaceState` after reading. Whether the fragment path is sufficient on all clients is a question the spike answers.
- **Web adapter:** uses the existing OAuth 2.1 server at tg.mctl.ai with a client bound to a new `toolprofile` profile `pa-dashboard`, PKCE in-page, access token kept in memory, no refresh token issued to this client.

### 3. Session, identity mapping, least privilege

`POST /apps/session` (in `internal/appshost`): calls `linking.VerifyInitData(raw, paBotToken, now)`; on success checks the user id is an enabled PA principal (the same predicate the PA webhook uses) and mints a short-lived token (TTL 10 min, audience `/mcp`, subject = principal, `prf=pa-dashboard`, `jti` recorded for replay refusal) through the existing local token signer used by `internal/auth` (exact signer chosen in task 3 after reading `internal/auth/localjwt`). One `initData` string mints at most one session (its `hash` is recorded until `auth_date + 5 min`), which closes replay of a captured `initData` inside its validity window. No refresh: on expiry the adapter re-reads `initData` (Telegram re-signs on each launch; if it is older than 5 min the user reopens the Mini App).

The `pa-dashboard` profile allows exactly four tools. Each handler derives the principal from the authenticated identity, and every query is `WHERE principal = $1`; a foreign id returns the same not-found as a missing id. `pa_dashboard_summary` returns connection server, state and granted scope names from `connection` rows, never `AccountID` secrets, token material, or KEK data.

### 4. MCP Task (persisted)

Table `pa_dashboard_tasks(id text pk, principal bigint, kind text, status text, status_message text, result jsonb <= 8 KiB, created_at, updated_at, expires_at)` with a partial unique index enforcing at most one `working` task per principal. `pa_dashboard_task_start` inserts the row then runs the deterministic "connector health snapshot" (reads the principal's connection rows, sleeps a bounded demo delay so closure can be tested, writes the result) in a goroutine with a 60 s context. No model call, no connector call, no budget reservation. On read, a `working` row older than its deadline is reported `failed: interrupted` (covers the `Recreate` restart).

Two surfaces over the same row, and the report names which a host used:

- **MCP Tasks protocol:** if task 2 confirms mcp-go v1.4.0 supports task-augmented `tools/call` with `tasks/get` / `tasks/result`, `pa_dashboard_task_start` is declared task-capable and the SDK's task store is backed by the table (an in-memory SDK store would not survive restart and is not used).
- **App-level fallback:** `pa_dashboard_task_get(task_id)`, an ordinary tool. This is how the Mini App host and most AI hosts will actually read it. It is not the PA run-loop job system (`internal/pa/jobs`), which stays untouched.

### 5. MCP Event (live + recovery)

Table `pa_dashboard_events(seq bigserial, id text unique, principal bigint, type text, subject jsonb, created_at)`, capped at 100 rows and 24 h per principal by a sweep in the same transaction as insert. The only event type in the spike is `task.status_changed`, written in the same transaction as the task status update.

- **Live (standardized):** while a Streamable HTTP session is open, the server sends `notifications/tasks/status` (if Tasks are supported) and/or `notifications/resources/updated` for a per-principal resource `pa://dashboard/state` (requires turning resource subscribe on for this profile only; `WithResourceCapabilities(false, false)` is otherwise unchanged). The host bridge forwards them to the App. One subscription per session; a second subscribe replaces the first.
- **Recovery (MCTL-specific):** `pa_dashboard_events(after_cursor, limit<=50)` returns events with `seq > cursor` in order. The App keeps the last acknowledged cursor in host memory only for the session; on reopen it starts from the cursor the server stores per principal (`last_ack_seq`, advanced by an `ack` argument), so a reopened Mini App gets each missed event once. Dedup is by event `id` client-side and by monotonic `seq` server-side. Delivery is at-least-once on the wire, exactly-once in the UI.
- **Not exposed:** the `mctl.events/v1` Valkey stream (`internal/events`) stays server-to-platform. The report documents that it is a different contract.

Single replica with `Recreate` means a live notification and the HTTP session are on the same process; multi-replica fan-out is out of scope and listed as a dependency for any implementation.

### 6. Comparison and report

`docs/reports/pa-dashboard-mcp-app-spike.md` with: inventory (section of this Current state, expanded), the diagram above, compatibility matrix (rows: Telegram iOS, Android, Desktop, Web (web.telegram.org iframe), ordinary web browser, Claude; columns: renders, bridge `tools/call`, live notification, task protocol vs fallback, theme/viewport, limitations), threat model, test evidence, dependencies and cost. Live-host rows for Claude are coordinated with #650 and marked `not tested` unless that issue's evidence exists.

### Threat model (summary; full table in the report)

| Threat | Control |
| --- | --- |
| Forged identity from WebView (`initDataUnsafe`, edited fields) | Raw `initData` only, HMAC with PA bot token, duplicate keys rejected (`VerifyInitData`) |
| Replay of captured `initData` | 5 min `auth_date` limit plus one-session-per-`hash` record |
| Token theft from WebView / iframe | Token in host closure memory only, never in URL, storage or iframe; App iframe sandboxed without `allow-same-origin`; TTL 10 min; no refresh token |
| Clickjacking / hostile framing | `frame-ancestors https://web.telegram.org` (telegram entry) or `'none'` (web entry); COOP same-origin |
| Malicious App document or XSS | Single embedded document, content-hash test, CSP `default-src 'none'`, nonce scripts, empty `ui.csp` domain lists |
| postMessage spoofing | Host accepts messages only from the iframe's window and allowlisted methods; App accepts only from `window.parent` |
| Cross-user / cross-tenant read | Principal from session only; every query scoped; foreign id = not found; isolation tests T3-T5 |
| Over-privileged tool access | `toolprofile` `pa-dashboard`, four read/bounded tools; no Telegram account tools, no connector writes |
| OAuth delegation / callback integrity | Unchanged: spike reuses `internal/pa/linking` (state, redirect, RFC 9207 `iss`, second `initData` check) and adds no callback |
| Event flooding / unbounded subscriptions | One subscription per session, 100 events / 24 h per principal, page 50, one running task per principal |
| Cost abuse | Task makes no model or upstream call; session minting rate-limited per Telegram user |

### Cost estimate

- Runtime: two small Postgres tables (bounded at 100 events and a handful of tasks per principal), no new service, no new paid resource, no model spend. Prototype is flag-off and not deployed.
- Effort: Phase A about 2 engineer-days; Phase B about 6-8 engineer-days including tests and the matrix runs; live AI-host evidence depends on #650.

## Alternatives

1. **A Telegram-only dashboard page next to `/pa/link/app`.** Fastest, but it is exactly the "separately implemented Telegram dashboard" the acceptance criteria forbid, and it would fork the UI from the MCP App used by AI hosts. Dropped.
2. **Load the App document directly as the Mini App URL (no host page).** Avoids the host layer but the document would then have to hold the session token and call `/mcp` itself, breaking the MCP Apps model (the App talks only to its host) and the "no credential in the App" rule. Dropped.
3. **Use the internal `mctl.events/v1` Valkey stream for dashboard events.** Already deployed, but it is a platform stream with its own ACL user and reference-only envelopes, not a per-user client channel; exposing it to a WebView would cross a trust boundary. Dropped in favour of a per-principal table plus standardized MCP notifications.
4. **Reuse `internal/pa/jobs` as the task.** Those jobs are model-driven and budget-reserving; using them would spend PA budget for a demo and conflate app-level jobs with MCP Tasks. Dropped.
5. **Native inline widgets (#1486).** Separate surface with no interactive state; explicitly not to be conflated.

## Platform impact

- **Migrations:** Phase B adds two tables (`pa_dashboard_tasks`, `pa_dashboard_events`) via the existing `internal/db` migration path, applied only when the code runs; additive, no change to existing tables. They can be dropped in rollback.
- **Backward compatibility:** No change to existing routes, tools, resources or `WithResourceCapabilities` for existing clients. New routes and tools register only when `PA_DASHBOARD_SPIKE_ENABLED=true`. `internal/pa/linking` is reused, not modified.
- **Resource impact:** Negligible; no new pods, no Valkey use, no model calls.
- **Risks and mitigations:**
  - Prototype accidentally enabled in production: flag defaults off; gitops values are not changed by this work; a config test asserts the default.
  - SDK lacks Tasks or subscriptions: fallback tools are first-class; the report records the gap rather than patching the SDK.
  - Telegram clients differ in how `initData` reaches the page under a strict CSP that forbids `telegram-web-app.js`: the spike measures it per client; if a client requires the script, the report proposes a pinned `script-src` hash exception for owner review rather than relaxing CSP silently.
  - Duplicate ownership with #1486 / #1497 / #650: the report has a relationship table and touches none of their deliverables.

## Owner amendment — 2026-12-06: persistent private dashboard and explicit gates

This section supersedes conflicting earlier wording in this document. Source evidence: mctl-telegram at [990f2cf2](https://github.com/mctlhq/mctl-telegram/tree/990f2cf2f15b11741058f6de56f190add4d974bc), [template schema](https://github.com/mctlhq/mctl-telegram/blob/990f2cf2f15b11741058f6de56f190add4d974bc/internal/dashboard/template.go), [template persistence](https://github.com/mctlhq/mctl-telegram/blob/990f2cf2f15b11741058f6de56f190add4d974bc/internal/db/dashboard_templates.go), [versioned Workspace resource](https://github.com/mctlhq/mctl-telegram/blob/990f2cf2f15b11741058f6de56f190add4d974bc/internal/mcpui/workspace.go). Existing TG template save is unconditional upsert and count-before-insert; lost update/quota race are static risks, not reproduced bugs. The TG account dashboard is distinct from the PA dashboard. Coordinate .github#393/#416, #376/#396, #405/#407 and tg#650/#1497/#1486. No shared/cross-source dashboard, wallet, new gateway, live connector data or native chat-history access in this slice.

**Gate:** approval of this revised proposal authorizes Phase A research/report only. Phase B executable prototype, schema migration, new route/tool/profile, test bot/real host/account activity and any deployment require a separately reviewed scope and explicit owner GO before starting. Phase B items below remain a proposed test/design envelope, not implementation instructions for this grant. No production configuration, release, activation or .status.yaml changes from this amendment. Preserve independent review and exact-digest approval.
### A. Canonical state / authority candidate (research only)
Propose a stable server-owned private instance, definition schema/version, immutable revision identifier and CAS counter. Existing tg-dashboard/v1 provides useful validation and binding patterns but is scoped to a Telegram account, with actions mark_read/save_draft; no automatic reuse of those actions or authorization model. Inventory all write/read paths and compare store reuse/adapter vs narrowly scoped PA persistence, with explicit principal mapping, quota and deletion/retention. One server-side authority; host local UI state is non-authoritative. Persist only allowlisted layout/filter metadata and source references; current authorized snapshots remain read projections, not portable copies of credentials or raw data. Do not expand tools/profile by stealth; propose exact delta if needed.
 
CAS design: expected revision on update; one transactional conditional write scoped by canonical owner/tenant and instance; explicit conflict and reload, no last-write-wins. New instances enforce quota in same serialized transaction (e.g. owner-row lock/transactional counter; evaluate SQLite and PG separately); concurrent distinct creates at limit and same-id updates tested. Revision history/undo only as a bounded proposal, not a new general storage service. Bind UI bundle version/digest independently of definition revision to avoid host cache ambiguity. Use a versioned resource URI or verified cache invalidation, not merely PADashboardVersion on a stable URI.
 
Cross-host launch: native MCP host, Web OAuth and Telegram initData must resolve same authenticated PA principal/tenant and permitted instance; source and grant checks at each fetch/refresh; no automatic linkage based on Telegram id passed as argument. Parent host token only in short-lived memory, no bearer in iframe/storage/URL; session replay consumption atomic, expiry/revocation checked on use. Pin origin/bridge source and method/tool allowlist, JSON-RPC message size, rate and outstanding calls; treat opaque iframe origin explicitly, enforce CSP inside srcdoc, deny external navigation/network, no arbitrary app HTML. Verify OAuth state/PKCE/redirect and code exchange independently of existing PA linking; if unsupported, report blocked. No claim of ready web OAuth from linking code alone.
 
Tasks and events: preserve existing task scope, no model/upstream calls. SDK verification must resolve capability advertisement per registry/session (do not claim per-profile support if global server flags cannot enforce it). Prefer fallback when unsupported; do not mutate shared capabilities. Persist cursor/ack per authorized instance and consumer, monotonically and with bounds; reject invalid/ahead-of-stream cursors and explicit retention gap triggers snapshot resync. Transactional event with task change, idempotent projection and no cross-host acknowledgement loss. Any new session/profile/cursor tables, worker, code or live test requires separate Phase B scope. Single-replica assumption is declared GitOps, not observed proof; assess crash/interruption and no stale task completion after expiry. Do not introduce a generic scheduler.
 
Phase A updates the estimate and dependency matrix for the revised slice; no new runtime or actual fixture execution under this grant. Planned Phase B uses synthetic identity/data and a separately reviewed flag-off implementation; no real accounts, test bot setup or deployment without explicit corresponding GO. Report original and amended acceptance separately, with VERIFIED_SOURCE/DECLARED/NOT_RUN/LIVE_PASS/FAIL labels.

