# Tasks: issue-1589-spike-pa-portable-personal-dashboard-mcp

Governance: GO_RESEARCH. Phase A (tasks 1-2, 12) is documentation and may merge after review. Phase B (tasks 3-11) is an evidence prototype behind `PA_DASHBOARD_SPIKE_ENABLED` (default false); it is not deployed, no gitops file is changed, and merging Phase B requires an independent evidence-based review and explicit owner approval.

## Phase A: research

- [ ] 1. Inventory: document PA dashboard state (none in this repo), MCP Apps resources (`internal/mcpui`, `internal/mcp/server.go` registration and `WithResourceCapabilities(false, false)`), the Telegram tile dashboard (`internal/dashboard`), Mini App linking (`internal/pa/linking/http.go`, `initdata.go`, `output.Sender.SendWebApp`), tool profiles (`internal/toolprofile`), events (`internal/events`), PA jobs (`internal/pa/jobs`), and the deployed flags in `services/labs/mctl-telegram/values.yaml`. — DoD: inventory section in `docs/reports/pa-dashboard-mcp-app-spike.md`, every claim citing a file or a dated gitops revision.
- [ ] 2. SDK verification: read `mark3labs/mcp-go v1.4.0` source for task-augmented `tools/call`, `tasks/get`, `tasks/result`, `notifications/tasks/status`, pluggable task store, and resource subscribe over Streamable HTTP; read the current SEP-1865 host bridge methods. — DoD: SDK compatibility matrix in the report with file/line citations; decision recorded whether the Tasks protocol path is built or only the fallback.

## Phase B: evidence prototype (flag off)

- [ ] 3. Config flag and profile: add `PA_DASHBOARD_SPIKE_ENABLED` (default false) to `internal/config`, and a `pa-dashboard` profile to `internal/toolprofile` allowing only `pa_dashboard_summary`, `pa_dashboard_task_start`, `pa_dashboard_task_get`, `pa_dashboard_events` (depends on 1). — DoD: config test asserts default false; toolprofile test asserts exactly four tools.
- [ ] 4. Session endpoint: `internal/appshost` `POST /apps/session` verifying raw `initData` with `linking.VerifyInitData` and the PA bot token, PA-principal check, one-session-per-`hash` record, 10-minute token with `prf=pa-dashboard`, per-user rate limit; registered only when the flag is on (depends on 3). — DoD: handler tests for valid, missing, malformed, bad signature, expired, replayed, non-principal; no input echoed in errors or logs (`internal/audit/redact.go` unchanged or extended).
- [ ] 5. Storage: migrations for `pa_dashboard_tasks` (one `working` per principal via partial unique index, 8 KiB result cap, expiry) and `pa_dashboard_events` (unique id, monotonic seq, 100 rows / 24 h per principal, per-principal `last_ack_seq`) in `internal/db`, SQLite and Postgres (depends on 3). — DoD: store tests on both backends including bounds and principal scoping.
- [ ] 6. Dashboard tools: implement the four tools in `internal/mcp` deriving the principal from the authenticated identity only; summary reads `connection` rows (server, state, scope names only); task runner is deterministic, 60 s bounded, no model or upstream call; interrupted `working` rows read as `failed` (depends on 4, 5). — DoD: unit tests; grep test that no token or KEK field is serialized.
- [ ] 7. MCP Tasks surface: if task 2 says supported, declare `pa_dashboard_task_start` task-capable with the store from task 5 behind the SDK task API; otherwise skip and record (depends on 2, 6). — DoD: `mcpprobe` or test client exercises `tasks/get` against the persisted row, or the report records why not.
- [ ] 8. Live events: emit `task.status_changed` in the task-update transaction; send `notifications/tasks/status` and/or `notifications/resources/updated` for `pa://dashboard/state` to the principal's open session, one subscription per session; resource subscribe enabled only for this profile (depends on 6). — DoD: test shows notification within 5 s; existing clients still see `subscribe=false`.
- [ ] 9. Portable UI: `internal/mcpui/pa_dashboard.html` as `ui://mctl-pa/dashboard` with `PADashboardVersion` and a content-hash test; bridge-only communication, capability detection, polling fallback, cursor-based catch-up with id dedup (depends on 6). — DoD: resource listed and readable via `mcpprobe` Apps step; no Telegram-specific branch in the document.
- [ ] 10. Web host page: `internal/appshost` `/apps/host` with Telegram and web launch adapters, sandboxed `srcdoc` iframe without `allow-same-origin`, source- and method-filtered postMessage bridge, token in closure memory, headers per `linking.pageHeaders` rules (`frame-ancestors https://web.telegram.org` vs `'none'`) (depends on 4, 9). — DoD: header tests; manual local run in a browser.
- [ ] 11. Evidence runs: local server plus a test PA bot (no production bot, no production DB) for Telegram iOS/Android/Desktop/Web where available; ordinary browser; Claude only if #650 provides a host route, otherwise `not tested` (depends on 10). — DoD: matrix cells cite logs/screenshots with dates; task-survives-closure and event-recovery traces attached.
- [ ] 12. Report completion: architecture diagram, threat model table, compatibility matrix, test plan with results, dependencies (#650, #1486, #1497, multi-replica fan-out, SDK), cost estimate, relationship table, recommendation for owner decision (depends on 1, 2, and 11 if Phase B ran). — DoD: report merged; issue comment links it; no production change made.

## Tests

- [ ] T1. `VerifyInitData` path through `/apps/session`: valid string mints a session; `initDataUnsafe`-style JSON, tampered `user`, duplicated key, wrong bot token, `auth_date` older than 5 min all return 401 and mint nothing.
- [ ] T2. Replay: the same `initData` string posted twice yields one session and one refusal.
- [ ] T3. Isolation (tasks): principal Alice cannot `pa_dashboard_task_get` Bob's task id; response is byte-identical to an unknown id.
- [ ] T4. Isolation (events): Alice's `pa_dashboard_events` never returns Bob's events at any cursor, including cursor 0.
- [ ] T5. Isolation (connectors and tokens): `pa_dashboard_summary` for Alice lists only Alice's connections and contains no access/refresh token, `AccountID` secret or KEK field (serialization assertion over the result JSON).
- [ ] T6. Least privilege: a `pa-dashboard` session calling `list_dialogs`, `send_message` or any PA connector write is refused; `tools/list` shows exactly four tools.
- [ ] T7. Session expiry: a token past 10 minutes is refused; no refresh token is ever issued to the dashboard client.
- [ ] T8. Task persistence: start task, drop the HTTP session (simulated Mini App close), open a new session for the same principal, read `completed` with the correct result.
- [ ] T9. Task restart: kill the server mid-task; after restart the task reads `failed: interrupted`, not `working`.
- [ ] T10. Task bounds: second concurrent start for the same principal refused; result above 8 KiB refused; 60 s deadline enforced.
- [ ] T11. Live event: with a session open, a task status change produces a notification within 5 s.
- [ ] T12. Recovery and dedup: close, generate 3 events, reopen with the stored cursor; exactly those 3 events arrive in order; re-delivery of the same ids does not duplicate them in the UI state.
- [ ] T13. Event bounds: 150 events for one principal retain only the newest 100; pages are at most 50; a second subscribe replaces the first.
- [ ] T14. Host hardening: `/apps/host?entry=telegram` sends `frame-ancestors https://web.telegram.org`; `entry=web` sends `'none'` and `X-Frame-Options: DENY`; iframe has `sandbox="allow-scripts"` only; bridge ignores messages from another window or with non-allowlisted methods.
- [ ] T15. Flag off: with `PA_DASHBOARD_SPIKE_ENABLED` unset, `/apps/session`, `/apps/host`, the four tools and `ui://mctl-pa/dashboard` are absent, and `WithResourceCapabilities` is unchanged.
- [ ] T16. Content-hash test for `pa_dashboard.html` and an assertion that the document contains no Telegram-specific API reference.

## Rollback

Phase A is documentation: revert the report commit. Phase B is inert unless `PA_DASHBOARD_SPIKE_ENABLED=true`, and this work never sets it in gitops; if it was set anywhere for a test, unset it (one restart). To remove the code, revert the merge commit; the two additive tables (`pa_dashboard_tasks`, `pa_dashboard_events`) hold only spike data and can be dropped by a down migration without affecting any existing PA, OAuth or Telegram table. No existing route, tool, resource or capability is modified, so nothing else needs reverting.
