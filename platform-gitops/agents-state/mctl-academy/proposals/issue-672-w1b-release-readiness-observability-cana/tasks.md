# Tasks: issue-672-w1b-release-readiness-observability-cana

Base: mctl-academy main `b6d28de209fdd5dac9c97779b6e2e2c63612d13c`. Two PRs: one in
**mctl-academy** (tasks 1-5) and one in **mctl-gitops** (tasks 6-8). Neither PR turns on
`ACADEMY_MCP` or `ACADEMY_MCP_AUTH`, deploys, merges or migrates. Synthetic data only.
PR #667 and PR #668 are not touched.

- [ ] 1. **mctl-academy**: add `server/academy/runtime-report.mjs` (`runtimeReport(env)`, `startRuntimeReport({ intervalMs, write })`). Export `FENCE_REVISION` from `server/academy/oauth-fence.mjs`, and call `startRuntimeReport()` from `server/index.mjs` after the start line. The timer is `unref()`'d at a 60 s interval. All lines go through a fixed-key-allowlist writer. — DoD: one `academy_runtime` line at boot and then one every 60 s, with keys exactly `level,msg,version,mcp_on,mcp_auth_on,fence`; the flags use the same checks as `server/app.mjs:112` and `isMcpAuthEnabled`; `npm run test:server` is green.
- [ ] 2. **mctl-academy**: `server/routes/account-connections.mjs` writes `oauth_db_conflict` (`op`, `code`, `outcome` = `retried`/`failed`) in the retry loop at `:111-119` and keeps the existing error log. (depends on 1, for the shared writer) — DoD: a unit test forcing 40P01 once and then twice yields one `retried` line, or one `retried` and one `failed` line; no user or client id appears.
- [ ] 3. **mctl-academy**: `server/auth.mjs` fence branch (`:431-437`) writes `oauth_fence_outcome` (`path` = relative path, `outcome:"refused"`, `status`) when the response is 5xx or a redirect whose `Location` carries `error=server_error`. (depends on 1) — DoD: an extension of `tests/oauth-fence.test.mjs` shows the line for a refused stale code and no line for a successful authorize; no `Location`, query, code or `state` is logged.
- [ ] 4. **mctl-academy**: extend `scripts/ci-image-smoke.sh` with boot C (`ACADEMY_MCP=on`, `ACADEMY_MCP_AUTH=on`, `https://academy.ci.invalid` for both URLs). It runs the 8 assertions in design.md B: PRM, AS metadata without `registration_endpoint`, 401 challenge, token endpoint 4xx JSON, register refused like the control path, `"oauthClient"` count 0 via `postgres:16-alpine psql`, anonymous tools unchanged, and the runtime line. Also assert boot A's runtime line has both flags at 0. Rename the CI step at `.github/workflows/ci.yml:288`. (depends on 1) — DoD: the CI image-smoke job is green on the PR, and a deliberately broken local run (for example AUTH on without `ACADEMY_MCP`) fails with a log tail.
- [ ] 5. **mctl-academy**: add `docs/mcp-release-runbook.md` (the steps 0-4 table in design.md D: who, action, verification query or tool, time budget, under 30 min total) and link it from `docs/mcp-oauth-request-fence.md` "Rolling the application back". Add a CHANGELOG entry only through release-please. — DoD: the runbook names `mctl_deploy_service action=update-config`, `mctl_get_service_pods` and `mctl_rollback_service`, and the exact VictoriaMetrics expressions for "off on every pod"; it keeps the fence doc's order verbatim; it contains no personal data.
- [ ] 6. **mctl-gitops**: in `platform-gitops/bootstrap/templates/observability/loki.yaml`, add an Academy `match` on `{namespace="labs", pod=~"labs-mctl-academy-.*"}` inside the labs block. It holds the counters and the three `academy_runtime_*` gauges from design.md C.1, with `max_idle_duration: 3m` on the gauges. (depends on 1-3 for the line shapes) — DoD: `helm template` renders; each regex is checked against the sample lines copied into the PR description (synthetic, from the task 1-3 tests); no capture group extracts an id, IP or token.
- [ ] 7. **mctl-gitops**: add modules `http_mcp_tools_list` and `http_mcp_me_challenge` to `infra-components/observability/blackbox/blackbox-exporter.yaml`; add VMProbes `academy-mcp`, `academy-mcp-me` and `academy-mcp-prm` to `blackbox/vmprobes.yaml` (60 s, public host); add `infra-components/observability/vm-rules/mctl-academy-mcp-alerts.yaml` with the 12 alerts in design.md C.4. `AcademyRuntimeReportMissing` and `AcademyMcpAuthOnWithoutFence` carry the `count(academy_runtime_fence{P}) > 0` arming guard, with a comment that removing it is an activation precondition. Add the Telegram route for `service="mctl-academy"` in `bootstrap/templates/observability/monitoring.yaml`. (depends on 6) — DoD: no login, user id or principal id in any file; labels `service: mctl-academy`; every alert has a `description` naming the runbook path.
- [ ] 8. **mctl-gitops**: add `infra-components/observability/vm-rules/tests/mctl-academy-mcp-alerts_test.yaml` with synthetic series. (depends on 7) — DoD: the repo's vmalert rule-test CI is green, with at least one fire case and one no-fire case per alert.

## Tests

- [ ] T1. Unit (mctl-academy): `runtimeReport` returns exactly the allowlisted keys. `ACADEMY_MCP="ON"` or `" on"` gives `mcp_on:0` (exact-string rule). `ACADEMY_MCP_AUTH=on` with `ACADEMY_MCP` unset never reaches the report, because boot refuses first (existing `tests/academy-mcp-auth-boot.test.mjs`).
- [ ] T2. Unit: the writer rejects unknown keys. No line from tasks 1-3 matches `/Bearer|[A-Za-z0-9_-]{32,}|@|\d+\.\d+\.\d+\.\d+/`.
- [ ] T3. Unit: `apiErrorLog` key order `level,msg,method,path,status,ms` is pinned, because the Promtail regex depends on it.
- [ ] T4. Unit: `oauth_db_conflict` retried/failed (task 2) and `oauth_fence_outcome` (task 3), as in their DoDs.
- [ ] T5. CI: `scripts/ci-image-smoke.sh` boots A, B and C pass on the PR image.
- [ ] T6. gitops: the vmalert unit tests in task 8, including "flags off and probes at 404: no alert", "auth on, 2 running pods, 1 fence report: critical after 2m", "auth on, 1 pod, fence 1: silent", "auth mixed for 11m: warning", and "running pods without heartbeat after arming: warning after 10m".
- [ ] T7. Manual review: the runbook dry-read by a second person against the fence doc. No live execution, since a flag change is out of scope.

## Rollback

- mctl-academy PR: revert the merge commit. The heartbeat and the two log lines disappear. `AcademyRuntimeReportMissing` is guarded by `count(academy_runtime_fence) > 0`, so it disarms once no pod reports, and nothing pages spuriously. The smoke script reverts with it. There is no schema change, so no migration step is needed.
- mctl-gitops PR: revert the merge commit. Argo CD removes the VMRule, the VMProbes, the blackbox modules and the Promtail stages. Probe series go stale. Nothing in Academy depends on them.
- Either revert is independent of the other. Neither touches `ACADEMY_MCP*`, the image tag or the database. If a probe ever generated unexpected load or log noise, delete only the three VMProbes first; the rest is passive.

## Amendment 2026-12-02 (independent review)

- [ ] A1. Logging-is-non-invasive tests per design.md amendment item 1 (depends on section A).
  — DoD: tests (a)-(d) exist and are red when the writer consumes the response or throws.
- [ ] A2. Gitops PR constraints per design.md amendment item 2: routing ids from Vault, no
  hostnames beyond `academy.mctl.ai`, the two self-report alerts held or disabled until the image
  with section A is live, and the "old image: silent until enabled" rule test.
- [ ] A3. Runbook and smoke additions per design.md amendment items 3-5. — DoD: the runbook
  contains the config-digest rollout check and the per-pod flag check after every tag bump; boot C
  asserts the garbage-bearer 401.
