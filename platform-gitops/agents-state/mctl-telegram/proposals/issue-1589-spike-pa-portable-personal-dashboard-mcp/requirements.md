# Spike: portable Personal Assistant dashboard as one MCP App, launched in a Telegram Mini App, with one MCP Task and one MCP Event

## Context

Issue mctlhq/mctl-telegram#1589 (parent #1312) asks for a research spike: pilot a
Personal Assistant (PA) personal dashboard as a single MCP App (SEP-1865,
`text/html;profile=mcp-app`) whose one UI source renders in three places: a
Telegram Mini App, an ordinary web page, and one compatible AI host. The spike
must prove, with traceable evidence, that per-user isolation holds, that one
bounded server-side MCP Task survives the Mini App being closed and reopened,
and that one event update reaches an open dashboard and is recovered after a
reconnect without duplicates. It must not be conflated with the native inline
Telegram widgets spike (#1486, see `docs/reports/telegram-widgets-spike.md`).

The repository already has every building block in isolation but not the
combination: raw Mini App `initData` verification (`internal/pa/linking/initdata.go`,
`VerifyInitData`), an MCP Apps resource pipeline (`internal/mcpui`, served by
`internal/mcp/server.go` behind `MCP_APPS_ENABLED`), per-principal PA connector
state (`internal/pa/connection`), and a reference-only event outbox
(`internal/events`). The governance line is GO_RESEARCH: the spike produces a
report, a design, a threat model, a compatibility matrix and a flag-off,
non-deployed evidence prototype; nothing is enabled in production without a
later independent review and explicit owner approval.

## User stories

- AS a PA user I WANT to open my personal dashboard from the PA bot as a Mini App SO THAT I can see my connectors, tasks and recent events without leaving Telegram.
- AS a PA user I WANT the same dashboard in a browser and in an AI host SO THAT I learn one UI, not three.
- AS a PA user I WANT a task I started to still be there, with its correct status or result, after I close and reopen the Mini App SO THAT closing Telegram does not lose work.
- AS a PA user I WANT new events to appear while the dashboard is open, and missed ones to appear once when I come back SO THAT I neither miss nor double-count updates.
- AS the platform owner I WANT a threat model, an SDK/host compatibility matrix, a test plan and a cost estimate SO THAT I can decide whether to fund an implementation.
- AS a security reviewer I WANT proof that one user's dashboard can never read another user's connectors, tasks, events or tokens SO THAT the Mini App surface does not widen the PA trust boundary.

## Acceptance criteria (EARS)

Deliverables

- WHEN the spike completes THE SYSTEM SHALL provide `docs/reports/pa-dashboard-mcp-app-spike.md` containing: the inventory, an architecture diagram, the SDK/host compatibility matrix, the threat model, the test plan with recorded evidence, dependencies and a cost estimate.
- THE SYSTEM SHALL keep exactly one dashboard UI source (one embedded HTML document served as one `ui://` resource); no Telegram-specific dashboard implementation SHALL exist.
- THE SYSTEM SHALL keep every prototype code path behind a new flag that defaults to off, and the spike SHALL NOT change `platform-gitops/services/labs/mctl-telegram/values.yaml`.

Identity and isolation (Mini App launch adapter)

- WHEN the Mini App launch adapter posts a raw `initData` string THE SYSTEM SHALL verify it server-side with `linking.VerifyInitData` against the PA bot token, accepting only the raw string, never `initDataUnsafe`.
- IF `initData` is missing, malformed, fails the HMAC check, or is older than the 5-minute `initDataMaxAge` THEN THE SYSTEM SHALL refuse with 401 and mint no session.
- WHEN `initData` verifies THE SYSTEM SHALL map the Telegram user id to the PA principal and mint a dashboard session that expires in at most 10 minutes, is bound to that principal, and is scoped to the dashboard tool allowlist only.
- IF the verified Telegram user is not an enabled PA principal THEN THE SYSTEM SHALL refuse the session.
- WHILE a dashboard session is in use THE SYSTEM SHALL derive the principal only from the session, never from a tool argument, URL parameter or postMessage payload.
- IF a dashboard tool is asked for a task, event or connection owned by another principal THEN THE SYSTEM SHALL answer exactly as for a non-existent id (not found), without revealing existence.
- THE SYSTEM SHALL never return a connector access token, refresh token, KEK material or session secret to the WebView, the iframe or any tool result.
- THE SYSTEM SHALL keep the dashboard session token in page memory only (no cookie, localStorage, sessionStorage or URL), and SHALL NOT pass it into the App iframe.
- IF a session expires while the dashboard is open THEN THE SYSTEM SHALL require a fresh `initData` exchange (Mini App) or a fresh OAuth token (web) and SHALL NOT offer a refresh token to the WebView.

Least privilege

- WHILE a request carries a dashboard session THE SYSTEM SHALL expose only the dashboard tools (`pa_dashboard_summary`, `pa_dashboard_task_start`, `pa_dashboard_task_get`, `pa_dashboard_events`) and SHALL refuse every other MCP tool, including the Telegram user-account tools.
- THE SYSTEM SHALL run the demonstration task without a model call and without a connector write, so it spends no PA budget (`internal/pa/jobs`) and holds no write scope.

MCP Task

- WHEN a user starts the demonstration task THE SYSTEM SHALL persist a task row (principal, task id, status, created/updated time, bounded result, expiry) before returning the task id.
- WHILE a task is running THE SYSTEM SHALL bound it to at most one running task per principal, a wall-clock limit of 60 seconds, and a result of at most 8 KiB.
- WHEN the Mini App is closed and reopened THE SYSTEM SHALL return the task's current persisted status and, once completed, its result for the same principal.
- WHEN the server restarts during a task THE SYSTEM SHALL mark the task `failed` with a bounded reason on the next read rather than reporting it `working` forever.
- WHERE the MCP host and SDK support the MCP Tasks protocol (task-augmented `tools/call`, `tasks/get`, `tasks/result`) THE SYSTEM SHALL expose the same persisted task through it; WHERE they do not THE SYSTEM SHALL expose it through the ordinary `pa_dashboard_task_get` tool, and the report SHALL state which path each host used.

MCP Event

- WHILE the dashboard is open THE SYSTEM SHALL deliver an event update for the principal's own task status change to the open dashboard within 5 seconds of the change.
- WHEN the dashboard reconnects after being closed THE SYSTEM SHALL return every event after the client's last acknowledged cursor, in order, each event exactly once by event id.
- THE SYSTEM SHALL bound event delivery: at most one live subscription per dashboard session, at most 100 retained events per principal, a retention of 24 hours, and at most 50 events per catch-up page.
- THE SYSTEM SHALL distinguish, in code and in the report, standardized MCP notifications (`notifications/tasks/status`, `notifications/resources/updated`) from the MCTL-specific cursor-based catch-up (`pa_dashboard_events`) and from the internal `mctl.events/v1` Valkey stream, which SHALL NOT be reachable from the WebView.

Host and origin hardening

- WHEN the web host page is served THE SYSTEM SHALL send a CSP built by the same rules as `linking.pageHeaders` (`default-src 'none'`, nonce scripts, `connect-src 'self'`) with `frame-ancestors` limited to `https://web.telegram.org` for the Mini App entry and `'none'` for the plain web entry.
- THE SYSTEM SHALL render the App document in a sandboxed iframe without `allow-same-origin`, and the host bridge SHALL accept postMessage only from that iframe's window and only the JSON-RPC methods it implements.

Comparison

- WHEN the spike report is written THE SYSTEM SHALL contain a row for each of: Telegram Mini App (iOS, Android, Desktop, Web where observed), ordinary web, and one AI host (Claude), each marked `works`, `works with caveats`, or `not tested`, using the status legend of `docs/platforms/compatibility.md`, with no cell claimed without cited evidence.

## Out of scope

- Production enablement, deployment, gitops changes, new paid resources, merging a prototype that is enabled by default (governance: GO_RESEARCH).
- New account linking, new connectors, OAuth delegation changes to `internal/pa/linking` (the linking flow is read and reused, not changed).
- Native inline Telegram widgets (#1486) and anything owned by #1497; ChatGPT and other AI-host submission/positioning (#650).
- Connector writes or model-driven work from the dashboard.
- A general MCP Tasks implementation for every tool, and a general MCTL event subscription API.
- Multi-replica fan-out of live events (the service runs one replica with `strategy: Recreate`).

## Open questions

- The issue says "inventory existing Personal Assistant dashboard". No PA dashboard exists in this repository: the only dashboard is the Telegram tile dashboard (`internal/mcpui/dashboard.go`, `internal/dashboard`), and the PA Mini App today is only the linking page (`/pa/link/app`). Assumption: "existing" refers to these plus any dashboard in another repo (for example mctl-portal); the inventory records that none was found here.
- Which bot hosts the Mini App: assumed the PA bot, because `VerifyInitData` is already wired to the PA bot token for linking. Using the login bot would need its own token and is not proposed.
- Which AI host to compare: assumed Claude, the only host `docs/platforms/compatibility.md` marks `works` against tg.mctl.ai. MCP Apps rendering in Claude is still "not measured here" in `docs/reports/mcp-apps-spike.md`; live-host testing is owned by #650 and the spike coordinates with it rather than duplicating it.
- Whether `mark3labs/mcp-go v1.4.0` (pinned in `go.mod`) implements the current MCP Tasks wire methods and resource subscriptions for Streamable HTTP. The earlier report states v1.0.0 carried task primitives; this must be verified in task 2, not assumed.
- The demonstration task's content: assumed a read-only "connector health snapshot" over the principal's own `connection.Connection` rows (state and granted scope, no upstream call), so it needs no budget or scope. The owner may prefer a different bounded task.
- Scope boundary with #1497 is not readable from this clone; the spike assumes #1497 owns any change to PA delivery surfaces beyond the dashboard and records the split in the report.

## Owner amendment — 2026-12-06: persistent private dashboard and explicit gates

This section supersedes conflicting earlier wording in this document. Source evidence: mctl-telegram at [990f2cf2](https://github.com/mctlhq/mctl-telegram/tree/990f2cf2f15b11741058f6de56f190add4d974bc), [template schema](https://github.com/mctlhq/mctl-telegram/blob/990f2cf2f15b11741058f6de56f190add4d974bc/internal/dashboard/template.go), [template persistence](https://github.com/mctlhq/mctl-telegram/blob/990f2cf2f15b11741058f6de56f190add4d974bc/internal/db/dashboard_templates.go), [versioned Workspace resource](https://github.com/mctlhq/mctl-telegram/blob/990f2cf2f15b11741058f6de56f190add4d974bc/internal/mcpui/workspace.go). Existing TG template save is unconditional upsert and count-before-insert; lost update/quota race are static risks, not reproduced bugs. The TG account dashboard is distinct from the PA dashboard. Coordinate .github#393/#416, #376/#396, #405/#407 and tg#650/#1497/#1486. No shared/cross-source dashboard, wallet, new gateway, live connector data or native chat-history access in this slice.

**Gate:** approval of this revised proposal authorizes Phase A research/report only. Phase B executable prototype, schema migration, new route/tool/profile, test bot/real host/account activity and any deployment require a separately reviewed scope and explicit owner GO before starting. Phase B items below remain a proposed test/design envelope, not implementation instructions for this grant. No production configuration, release, activation or .status.yaml changes from this amendment. Preserve independent review and exact-digest approval.
### Additional mandatory Phase A acceptance and proposed Phase B proof
- Define one stable opaque dashboard instance ID bound to the canonical PA principal/tenant, one immutable definition revision and monotonic expected-revision CAS (not a timestamp or UI resource URI). Use a synthetic private saved view with safe allowlisted presentation filters; no persisted credentials, raw connector output or private chat data. Distinguish dashboard instance, bundle digest/schema version, document revision, task ID and native host session. Compare reusing TG store versus a narrowly scoped PA adapter; do not conflate TG account and PA principal or assume a new store.
- Design creation/preview/save and reload of a bounded typed definition. Model-assisted creation is a design hypothesis; deterministic fixture is sufficient for the first read-only portability proof, no LLM invocation on refresh. Propose a separately authorized edit path for CAS proof; keep the existing four runtime tools unchanged unless a separately reviewed explicit allowlist delta is necessary. No AI-generated executable JS or arbitrary source names.
- Planned fixture proof: same owner and instance/revision, same persisted allowed filters after close/reopen in Mini App, browser and one compatible AI host (ChatGPT or Claude, only if actual account/host support and test GO exist). Distinguish UI rendering from authorized persistence, host wake and provider availability. Unsupported/not-run is explicit, not PASS.
- Require stale concurrent writer refusal without lost update, atomic concurrent create quota, wrong principal/tenant and stale/revoked grant refusal at read/refresh/reconnect, and explicit stale/unavailable source status. No user ID in trusted payload from client.
- Event delivery is at-least-once, idempotent projection by event ID, not a guarantee of exactly-once wire delivery or a single global per-principal acknowledgement. Scope cursor to authorized instance + consumer/device; report retention gaps and resync from canonical snapshot. Closing one host must not advance another host's acknowledgement. Tasks/Events support measured per host/version, app-level fallback clearly labelled.
- Separate parent host short-lived bearer from iframe: no connector credential, KEK or session bearer in iframe, URLs or persistent client storage. Verify exact issuer/audience/profile/subject/revocation and disabled principal on each request; native host OAuth must map to the same verified PA principal or fail closed. Signed Telegram initData does not itself grant connector access. Phase A resolves apparent contradiction in original token-to-WebView wording; browser host memory may hold only a narrow short-lived session if approved later.

