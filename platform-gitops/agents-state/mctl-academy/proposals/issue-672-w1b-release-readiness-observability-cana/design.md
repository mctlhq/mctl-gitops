# Design: issue-672-w1b-release-readiness-observability-cana

All citations are to `mctlhq/mctl-academy` main at
`b6d28de209fdd5dac9c97779b6e2e2c63612d13c` (2026-12-02) unless prefixed `gitops:`, which means
`mctl-gitops/platform-gitops/` as checked out for this run.

## Current state

### Flags and mounting
- `ACADEMY_MCP` is checked as the exact string `"on"`: `server/app.mjs:112` loads the catalog, and `server/academy/mcp.mjs:153-154` mounts `/mcp`.
- `ACADEMY_MCP_AUTH` is checked by `isMcpAuthEnabled` (`server/academy/mcp-auth.mjs:89-91`). `readMcpAuthConfig` (`:122-163`) refuses it without `ACADEMY_MCP=on`, and requires same-origin `PUBLIC_BASE_URL`/`BETTER_AUTH_URL`, which must be `https:` when `NODE_ENV=production` (`server/auth.mjs:26`). The image sets `NODE_ENV=production` (`Dockerfile:25`).
- With the auth config valid, `mountPersonalMcp` mounts the PRM, the AS metadata and `/mcp/me` (`server/app.mjs:116-133`, `server/academy/mcp-me.mjs:197+`). It also adds a 20/min limiter on `POST /api/auth/oauth2/token|revoke` (`server/app.mjs:126-133`, `MCP_AUTH_INVARIANTS.tokenEndpointRateMax`, `mcp-auth.mjs:40`).
- Client-writing provider paths are rewritten to `/api/auth/__blocked__` (`server/auth.mjs:413-421`). Clients are created server-side only. The AS metadata has no `registration_endpoint` (asserted in `tests/academy-mcp-auth-provider.test.mjs:38`).
- No pod reports its flag state anywhere. The boot logs only `Starting mctl-academy Hono server ...` (`server/index.mjs:6`).

### Logging that exists
- `apiErrorLog` writes `{"level","msg":"api_response","method","path","status","ms","code?"}` for every response with status >= 400. It records the path only, no query, IP, user agent or user id (`server/middleware/request-log.mjs:1-68`).
- It is mounted on `/api/*` (`server/app.mjs:52`), on the anonymous `/mcp` router (`server/academy/mcp.mjs:89`) and on the `/mcp/me` router (`server/academy/mcp-me.mjs:96`). Responses on `/mcp`, `/mcp/me` and `/api/auth/oauth2/token` with status 401, 403, 429 or 5xx are therefore already one line each, with `path` and `status`.
- The rate limiter writes throttled `[rate-limit] ...` warnings: no `cf-connecting-ip`, store at capacity, and quota rejections (`server/middleware/rate-limit.mjs`). These are throttled to one line per minute per kind, so they are a presence signal, not a count. The `api_response` 429 line is the count.
- Limits: anonymous `/mcp` 60/min per IP (`server/academy/mcp.mjs:34-35`); `/mcp/me` 60/min per IP plus 60/min per token row (`mcp-me.mjs:86-93`, `mcp-auth.mjs:37-39`).
- Fence: `captureOauthStamp` logs `[mcp-auth] request fence capture failed: <code>` (`server/auth.mjs:197-203`). An unstamped consent answers 503 `temporarily_unavailable` (`server/auth.mjs:431-436`). A stale write is skipped by the database trigger without an error, and the caller gets the consent redirect or `error=server_error` (`docs/mcp-oauth-request-fence.md`, "Definitions"). The raising cases are `P0001` (`migrations/1755400000000_oauth-request-fence.mjs:109-332`). There is no log line for a refusal.
- 40P01/40001: the connections route retries once (`server/routes/account-connections.mjs:6,111-119`). It logs only the final failure (`[connections] revocation failed: <code>`). A successful retry leaves no trace.

### Smoke and runbook
- `scripts/ci-image-smoke.sh` boots the built image twice: flag off (asserting 404 on every MCP/OAuth path) and `ACADEMY_MCP=on` (`tools/list` names). CI runs it at `.github/workflows/ci.yml:289` against a `postgres:16-alpine` container with TLS. There is no `ACADEMY_MCP_AUTH=on` boot. The in-process equivalents are `tests/helpers/mcp-auth-probe.mjs:36-46` (`BASE_STATUS_MCP_AUTH_ON`) and `tests/academy-mcp-auth-boot.test.mjs`.
- The rollback order and the activation rule exist only as prose (`docs/mcp-oauth-request-fence.md:82-104`). The doc assigns no owner, verification method or time budget.

### Platform monitoring patterns that exist (gitops)
- `gitops:bootstrap/templates/observability/loki.yaml:208-260`: a Promtail `match` block on `{namespace=~"labs|admins"}` with `regex` + `metrics` stages that turns log lines into counters. seerrsense uses it because it "exposes no /metrics". The counters carry the stream labels (`namespace`, `pod`, ...) (`gitops:infra-components/observability/vm-rules/seerrsense-alerts.yaml:1-9,28-33`).
- `gitops:infra-components/observability/blackbox/blackbox-exporter.yaml:60-81` defines modules `http_2xx` and `http_redirect`. `blackbox/vmprobes.yaml` holds one `VMProbe` per job, with alerts in `vm-rules/blackbox-alerts.yaml`.
- Every VMRule file has a unit test in `gitops:infra-components/observability/vm-rules/tests/` (for example `seerrsense-alerts_test.yaml`).
- `kube_deployment_status_replicas_available` is already used in rules (`gitops:vm-rules/mctl-alice-alerts.yaml:66`), so kube-state-metrics series exist.
- No `academy` match appears in vm-rules, blackbox or the Promtail stages. The only Academy observability object is a private usage dashboard (`gitops:infra-components/observability/grafana-dashboards/mctl-academy-usage-dashboard-configmap.yaml`). No `ACADEMY_MCP` value exists in `gitops:services/labs/mctl-academy/values.yaml`.

### Deployed state checked
- `gitops:services/labs/mctl-academy/values.yaml`:
  - image `ghcr.io/mctlhq/mctl-academy:0.1.107`, digest `sha256:db274420...`;
  - `env:` holds only `APP_ENV` and `MCTL_ACADEMY_STATS_ADMINS`, with no `ACADEMY_MCP*`;
  - `envFrom` reads `labs-mctl-academy-db-creds` and `mctl-academy-secrets`. The ExternalSecret maps only `GITHUB_CLIENT_ID/SECRET`, `PUBLIC_BASE_URL`, `BETTER_AUTH_SECRET` and `BETTER_AUTH_URL`;
  - no `replicaCount` (chart default 1, `gitops:helm-charts/base-service/values.yaml:94`), `metrics.enabled` defaults to false (`:258`);
  - hosts `academy.mctl.ai` and `labs-mctl-academy.mctl.ai`.
- `mctl_get_service_status(labs, mctl-academy)`: Argo CD `Healthy`/`Synced`, project `apps`, imageTag `0.1.107`, host `academy.mctl.ai`, hasDatabase true.
- `mctl_get_service_pods(labs, mctl-academy)`: one pod `labs-mctl-academy-base-service-f6c587dcb-mlpt5`, Running, 0 restarts, container image reported as `sha256:219637d6...`. That differs from the values digest and is probably image ID versus manifest digest, but this was not verified.
- `mctl_get_service_logs(labs, mctl-academy, 24h, 30 lines)`:
  - `api_response` JSON lines are present on stdout, confirming the log shape Promtail would match;
  - stream labels include `namespace=labs`, `pod=labs-mctl-academy-base-service-...`, `app=base-service`, `job=labs/base-service`;
  - a burst of `too many connections for role "labs-mctl-academy"` (SQLSTATE 53300) at 2026-12-01T16:15Z produced 500s on `/api/attempts`.
- Not observed: Vault contents (whether `ACADEMY_MCP*` could arrive through `mctl-academy-secrets`). The ExternalSecret mapping lists no such key, so a Vault-only flag is not possible through this secret. Whether Promtail's metrics stage sets `max_idle_duration` was not observed: a grep for `idle` in `loki.yaml` returned nothing, so the Promtail default applies. Live VictoriaMetrics series were not queried, because no read tool for them is available in this run.

## Proposed solution

Four deliverables, split across two repos. Nothing in them turns a flag on.

### A. Runtime self-report and two missing log lines (repo: mctl-academy)

1. New module `server/academy/runtime-report.mjs`:
   - `runtimeReport(env)` returns `{ level:"info", msg:"academy_runtime", version, mcp_on, mcp_auth_on, fence }`;
   - `version` comes from `package.json` (already read for release-please);
   - `mcp_on = env.ACADEMY_MCP === "on" ? 1 : 0`;
   - `mcp_auth_on = isMcpAuthEnabled(env) ? 1 : 0`, the exact checks the routes use;
   - `fence = 1` is a constant exported by `server/academy/oauth-fence.mjs` (`FENCE_REVISION = "1755400000000"`), so any image built from this code reports it. An earlier image emits no `academy_runtime` line at all, and the alerting treats that silence as "fence unknown" (see C);
   - `startRuntimeReport({ intervalMs = 60_000, write })` writes the line once after `app` is built (from `server/index.mjs`, after the existing start line), then every 60 s on an `unref()`'d timer.

   Numeric 0/1 fields, rather than strings, let Promtail `Gauge`/`set` stages read them directly without a `labels` stage. That keeps Loki stream cardinality unchanged.
2. `server/routes/account-connections.mjs`: in the retry loop, write `{"level":"warn","msg":"oauth_db_conflict","op":"revoke","code","outcome":"retried"|"failed"}` before `continue` and before the 500. The existing `console.error` stays.
3. `server/auth.mjs` (fence branch, `:431-437`): after `oauthFenceScope.run(...)`, inspect the response. If the status is >= 500, or it is a 3xx whose `Location` search params carry `error=server_error`, write `{"level":"warn","msg":"oauth_fence_outcome","path":rel,"outcome":"refused","status"}`. The `Location` itself is never written.
4. Every new line goes through one writer that accepts only a fixed key set (a small allowlist in the module), so a later edit cannot add an id by accident. A unit test asserts the exact key set and that no value matches a token or UUID pattern.

### B. AUTH-on image smoke (repo: mctl-academy)

Extend `scripts/ci-image-smoke.sh`. A sibling script was rejected because one script keeps cleanup and log tails in one place.
- Generalise `boot()` to take a base URL. Boots A and B keep `http://localhost:$port`.
- **Boot C** on port 8082:
  - env `ACADEMY_MCP=on ACADEMY_MCP_AUTH=on PUBLIC_BASE_URL=BETTER_AUTH_URL=https://academy.ci.invalid`. Production mode requires `https:`; the `.invalid` TLD is reserved, so nothing resolves;
  - synthetic secrets only, as now;
  - curl talks to `localhost:8082`, and the URLs are configuration only.
- Assertions, each through `expect`-style helpers with `jq`:
  1. `GET /.well-known/oauth-protected-resource/mcp/me` returns 200, `.resource == "https://academy.ci.invalid/mcp/me"`, and `.authorization_servers` contains `https://academy.ci.invalid/api/auth`.
  2. `GET /.well-known/oauth-authorization-server/api/auth` returns 200, with `.issuer` as above, `.token_endpoint` non-empty, `.code_challenge_methods_supported == ["S256"]` and `.registration_endpoint == null`.
  3. `POST /mcp/me` (JSON body, no `Authorization`) returns 401, and the `WWW-Authenticate` header contains `resource_metadata="https://academy.ci.invalid/.well-known/oauth-protected-resource/mcp/me"`.
  4. `POST /api/auth/oauth2/token` with form body `grant_type=authorization_code&code=ci-bogus&client_id=ci-none&code_verifier=...` returns a 4xx in {400, 401} with a JSON `error` field. 404 means not mounted; 5xx means broken.
  5. `POST /api/auth/oauth2/register` returns the same status as `POST /api/auth/oauth2/__control__`, the unknown-path control the in-process probe uses (`tests/helpers/mcp-auth-probe.mjs:48`).
  6. `docker run --rm --network host postgres:16-alpine psql "$DB_URL" -tAc 'select count(*) from "oauthClient"'` returns `0`. This reuses the image CI already pulled, and boot C applies the migrations at boot (`server/db.mjs`).
  7. Anonymous `tools/list` on 8082 is still exactly `["academy_catalog","academy_course"]`.
  8. `docker logs` of C contains an `academy_runtime` line with `"mcp_on":1,"mcp_auth_on":1,"fence":1`. Boot A's line has both flags at 0.
- The CI step name at `.github/workflows/ci.yml:288` becomes "Boot and probe (flag off, MCP on, MCP+AUTH on)".

### C. Signals, probes and alerts (repo: mctl-gitops, one PR)

1. **Promtail stages** (`bootstrap/templates/observability/loki.yaml`): a nested `match` with selector `{namespace="labs", pod=~"labs-mctl-academy-.*"}` inside the existing labs block. Its stages, all `Counter`/`inc` unless noted:
   - `academy_mcp_unauthorized_total`, `academy_mcp_forbidden_total`, `academy_mcp_rate_limited_total`, `academy_mcp_server_error_total`: regex on `"msg":"api_response".*"path":"/mcp(/me)?","status":(401|403|429|5\d\d)`. One regex per counter, plus a separate `_me_` family keyed on `/mcp/me`, so endpoint and status need no Loki labels.
   - `academy_oauth_token_rate_limited_total`, `academy_oauth_token_server_error_total`: the same regex with path `/api/auth/oauth2/token`.
   - `academy_oauth_fence_refused_total`: `"msg":"oauth_fence_outcome"`.
   - `academy_oauth_db_conflict_failed_total` and `academy_oauth_db_conflict_retried_total`: `"msg":"oauth_db_conflict"` with `"outcome":"failed"` or `"outcome":"retried"`.
   - `academy_rate_limit_no_client_ip_total`: `\[rate-limit\] no cf-connecting-ip`.
   - Gauges with `action: set` from the numeric fields of `academy_runtime`: `academy_runtime_mcp_on`, `academy_runtime_mcp_auth_on`, `academy_runtime_fence`. `max_idle_duration` is set to 3m, so a deleted pod's series disappear within 3 minutes and a live pod (60 s heartbeat) never goes idle.

   No regex captures a user id, IP or token. The lines it matches carry none, per section A.
2. **Blackbox modules** (`infra-components/observability/blackbox/blackbox-exporter.yaml`), with no new exporter:
   - `http_mcp_tools_list`: POST, headers `content-type: application/json` and `accept: application/json, text/event-stream`, body `{"jsonrpc":"2.0","id":1,"method":"tools/list"}`, `valid_status_codes: [200]`, `fail_if_body_not_matches_regexp: ["academy_catalog"]`.
   - `http_mcp_me_challenge`: POST with `{}`, `valid_status_codes: [401]`, `fail_if_header_not_matches: WWW-Authenticate =~ resource_metadata=`.
   - The existing `http_2xx` is reused for the PRM.
3. **VMProbes** (`blackbox/vmprobes.yaml`), each at a 60 s interval through the public host `https://academy.mctl.ai`:
   - job `academy-mcp` on `/mcp`;
   - job `academy-mcp-me` on `/mcp/me`;
   - job `academy-mcp-prm` on `/.well-known/oauth-protected-resource/mcp/me`.

   The probes go through Cloudflare on purpose. An in-cluster probe would lack `CF-Connecting-IP`, land in the shared no-IP bucket and trigger the `no cf-connecting-ip` warning (`rate-limit.mjs`). At 1 request per minute against 60/min limits, the probes stay far from the limit. While a flag is off they record `probe_success=0` (404), and the alerts below are gated on the flag gauges, so nothing fires.
4. **Alerts**: new `infra-components/observability/vm-rules/mctl-academy-mcp-alerts.yaml`, with `service: mctl-academy`, `severity` as listed, and no logins or ids. Here `P` = `pod=~"labs-mctl-academy-.*", namespace="labs"`, and `MCP_ON` = `max(academy_runtime_mcp_on{P}) > 0`.

| Alert | Expression (sketch) | for | Severity |
|---|---|---|---|
| AcademyMcpUnavailable | `probe_success{job="academy-mcp"} == 0 and on() MCP_ON` | 5m | warning |
| AcademyMcpMeChallengeBroken | `min(probe_success{job=~"academy-mcp-me\|academy-mcp-prm"}) == 0 and on() max(academy_runtime_mcp_auth_on{P}) > 0` | 5m | warning |
| AcademyMcpServerErrors | `sum(increase(academy_mcp_server_error_total{P}[10m]) + increase(academy_mcp_me_server_error_total{P}[10m])) > 0` | 0m | warning |
| AcademyMcpAuthFailuresHigh | `sum(increase(academy_mcp_me_unauthorized_total{P}[15m])) > 100 or sum(increase(academy_mcp_me_forbidden_total{P}[15m])) > 30` | 0m | info |
| AcademyMcpRateLimited | `sum(increase(academy_mcp_rate_limited_total{P}[10m]) + increase(academy_mcp_me_rate_limited_total{P}[10m])) > 30` | 0m | warning |
| AcademyNoClientIp | `sum(increase(academy_rate_limit_no_client_ip_total{P}[10m])) > 0` | 0m | warning |
| AcademyTokenEndpointErrors | `sum(increase(academy_oauth_token_server_error_total{P}[10m])) > 0 or sum(increase(academy_oauth_token_rate_limited_total{P}[10m])) > 20` | 0m | warning |
| AcademyFenceRefusals | `sum(increase(academy_oauth_fence_refused_total{P}[30m])) > 3` | 0m | info |
| AcademyOauthDeadlockFailed | `sum(increase(academy_oauth_db_conflict_failed_total{P}[30m])) > 0` | 0m | warning |
| AcademyMcpAuthOnWithoutFence | `max(academy_runtime_mcp_auth_on{P}) > 0 and on() count(kube_pod_status_phase{namespace="labs",pod=~"labs-mctl-academy-.*",phase="Running"} == 1) > count(academy_runtime_fence{P} == 1)` | 2m | critical |
| AcademyRuntimeReportMissing | `count(kube_pod_status_phase{...Running} == 1) > (count(academy_runtime_fence{P}) or vector(0))` | 10m | warning |
| AcademyMcpAuthFlagMixed | `min(academy_runtime_mcp_auth_on{P}) != max(academy_runtime_mcp_auth_on{P})` | 10m | warning |

   Rationale:
   - The thresholds assume today's single replica and the 60/min per-IP limits. 30 rejections in 10 minutes is half a client's full minute, sustained.
   - 401s are expected in normal OAuth discovery (the first unauthenticated call), so they are `info` with a high threshold.
   - 5xx and failed 40P01 are rare by construction (`docs/mcp-oauth-request-fence.md`, "Known remaining cases"), so any occurrence warns.
   - `AcademyRuntimeReportMissing` is the "unknown is not off" rule. While pods of the current image (0.1.107, which predates section A) run, it would fire as soon as merged. The gitops PR therefore ships it, together with `AcademyMcpAuthOnWithoutFence`, with a guard `and on() count(academy_runtime_fence{P}) > 0`, so it arms only once a heartbeat image has rolled out. Task 7 records that removing the guard is part of activation readiness.
5. **Rule tests**: `vm-rules/tests/mctl-academy-mcp-alerts_test.yaml`, using synthetic series only (pod names like `labs-mctl-academy-base-service-test-a`), cover each alert's fire and no-fire cases. They include "flags off, probes failing: silent" and "two pods, one without fence, auth on: critical".
6. **Routing**: reuse the Telegram route pattern seerrsense uses in `bootstrap/templates/observability/monitoring.yaml`, matching `service="mctl-academy"`. This is pending the owner's answer in Open questions.

### D. Rollback runbook (repo: mctl-academy)

New `docs/mcp-release-runbook.md`, linked from `docs/mcp-oauth-request-fence.md` "Rolling the application back". It restates, and does not change, the fence doc's order.

| Step | Who | Action | Verified by | Budget |
|---|---|---|---|---|
| 0 Decide | Academy owner (or on-call platform admin if unreachable for 15 min during a critical alert) | Decide rollback | Alert or report | 5 min |
| 1 Flag off | Platform admin | `mctl_deploy_service action=update-config` with `ACADEMY_MCP_AUTH` removed or set to `off`. `ACADEMY_MCP` is unchanged unless `/mcp` itself is the problem. Values are colon-free, so `env_vars` is safe (CLAUDE.md) | `mctl_get_workflow_status` Succeeded; `mctl_get_service_status` Synced/Healthy | 5 min |
| 2 Observe off on every pod | Platform admin | Wait for the rollout | `mctl_get_service_pods` lists only pods created after step 1; `max(academy_runtime_mcp_auth_on{P}) == 0` and `count(academy_runtime_fence{P}) == running pods` for 2 consecutive minutes; `curl -X POST https://academy.mctl.ai/mcp/me` returns 404 | 5 min |
| 3 Earlier image | Platform admin | Only after step 2. `mctl_rollback_service` to the earlier tag. Never run a migration `down`, and the schema stays | `mctl_get_service_status`; boot log has no `[boot] Fatal`; `AcademyRuntimeReportMissing` may fire if the earlier image predates A. That is expected, and then the flags are known off from step 1's config, not from the heartbeat | 10 min |
| 4 Close | Academy owner | Note the incident on the issue, without personal data | - | 5 min |

The target is under 30 minutes from decision to the earlier image serving. The runbook also states:
- The flag stays off while any earlier image serves.
- An `action=deploy` tag bump has erased `env:` before (CLAUDE.md). After any tag bump, check the `academy_runtime` gauges before assuming the flags held.
- The privilege check and the database-restore notes stay in the fence doc.

## Alternatives

1. **A `/metrics` endpoint (prom-client) plus `metrics.enabled` in the chart.** This gives precise counters and labels. It was dropped because it adds a dependency and a new port, needs a VMServiceScrape and a chart values change, and the issue asks to reuse existing patterns. The seerrsense Promtail path proves log-derived counters work on this platform. The `api_response` lines already exist, and the cost is one heartbeat line per pod per minute.
2. **Report flags on `/readyz` or `/healthz` and probe that.** This was dropped as the consistency signal. A probe through the ingress reaches one pod per scrape, so it cannot show "every pod". The heartbeat gauge carries the `pod` label from the log stream.
3. **Derive flag consistency from the Deployment spec (kube-state-metrics or Argo CD).** kube-state-metrics does not export container env. The spec describes intent, not what each running process read, and old ReplicaSet pods during a rollout are exactly the case the rule is about. This was rejected as the primary signal. It remains a cross-check in runbook step 2 through `mctl_get_service_pods`.
4. **A separate `ci-image-smoke-auth.sh`.** This was rejected because it duplicates boot, cleanup and log-tail logic. One script with three boots keeps the CI step's failure output uniform.

## Platform impact

- **Migrations:** none, and no schema change. The fence schema is untouched.
- **Backward compatibility:** the new log lines are additive. With both flags off (production today), behaviour is unchanged except one `academy_runtime` info line per minute. The `/mcp` and `/mcp/me` probes record 404s, which the gated alerts ignore. Earlier images emit no heartbeat. That is handled explicitly as "unknown", which is never "off".
- **Resources:**
  - about 1,440 extra log lines per pod per day, which is small next to normal traffic;
  - about 14 new Promtail-derived series per pod, and 3 probe jobs at 60 s on the existing blackbox-exporter;
  - no Academy CPU or memory change worth measuring;
  - CI time increases by one container boot (about 10-20 s).
- **Privacy:**
  - every added line uses a fixed key allowlist (A.4), and Promtail matches only fixed strings;
  - probes use synthetic, unauthenticated requests, with no token or account;
  - the gitops files carry no login or principal id. `values.yaml` already contains `MCTL_ACADEMY_STATS_ADMINS`, and that is not copied anywhere.
- **Risks and mitigations:**
  - (a) Promtail regex drift if `api_response` key order changes. The unit test in A pins the key order `level,msg,method,path,status,ms`, and the gitops rule tests use that exact line.
  - (b) Fence refusals are only partly observable (Open questions). This is documented in the runbook, so a quiet counter is not read as "no refusals".
  - (c) Single-replica in-memory rate limits. Probes are well below the limits.
  - (d) The production 53300 `too many connections` burst on 2026-12-01 shows the role's connection limit can be reached today. `/mcp/me` adds database reads per call (bearer verify, attempt log). This is flagged for the activation decision, not solved here.
  - (e) Scope: nothing here activates a flag, deploys or merges. The implementer opens one mctl-academy PR (A, B, D) and one mctl-gitops PR (C), both for human and `claude-review.yml` review, and this proposal needs an independent review before approval.

## Amendment 2026-12-02 (independent review, mctlhq/mctl-academy#672 comment 7330311358)

Binding for the implementer; text-only change to this proposal.

1. **The new logging must not change the fenced request.** Section A.2 and A.3 touch the
   retry loop of `server/routes/account-connections.mjs` and the fence branch of
   `server/auth.mjs` (~:431-437). Tests required: (a) with the new line enabled the
   response status, headers and body of the fenced handler are identical to the baseline
   (the response is not consumed or altered); (b) an exception inside the log writer (a
   throwing `write`) cannot fail or alter the request; (c) the existing
   `tests/oauth-fence*.test.mjs` and `tests/account-connections*.test.mjs` pass unchanged;
   (d) the logged `path` never carries a query string (OAuth `code` and `state` live there).
2. **Public-repo and ordering rules for the gitops PR (section C).** mctl-gitops is public:
   alert routing reuses the existing Telegram route pattern, chat ids come from Vault
   through an ExternalSecret, and nothing beyond the already public `academy.mctl.ai`
   hostname is written into values or rules. The self-report `academy_runtime` exists only
   from the first image that contains section A (0.1.107 and 0.1.108 do not emit it), so
   `AcademyRuntimeReportMissing` and `AcademyMcpAuthOnWithoutFence` would fire on merge.
   The rules PR is therefore either held until that image is live, or ships those two alerts
   disabled with a named follow-up to enable them; a rule test "old image: silent until
   enabled" covers it.
3. **Open question on the pod image digest is resolved.** The pod's reported image is the
   image config digest (observed 2026-12-02: `sha256:df632a71...` equals the `.config.digest`
   of the tag's platform manifest), while `values.yaml` `image.digest` is the manifest/index
   digest; they are different objects, not a mismatch. The runbook states the rollout check
   "pod config digest == tag manifest config digest" in addition to the `fence=1` self-report.
4. **Flags and tag bumps.** Plain `env:` in `values.yaml` holds only `APP_ENV` and
   `MCTL_ACADEMY_STATS_ADMINS`; any `ACADEMY_MCP*` value would live in the secret-backed
   env, which this proposal does not read. The runbook names where the flags are set and
   requires a per-pod `academy_runtime` check after every tag bump.
5. **Boot C smoke addition.** An unauthenticated `POST /mcp/me` with a bearer-shaped garbage
   token must answer 401 with the `WWW-Authenticate` challenge, never 5xx.
