# W1b release readiness: observability, canary, AUTH-on image smoke and rollback runbook for /mcp

## Context

Issue #672 (child of epic #634, refs #661) asks for the release-readiness layer the
Academy MCP endpoints need **before** anyone switches `ACADEMY_MCP` or
`ACADEMY_MCP_AUTH` on. On current `main` (b6d28de209fdd5dac9c97779b6e2e2c63612d13c) the
only per-request trace is one JSON `api_response` line for responses with status
>= 400 (`server/middleware/request-log.mjs:42-68`), which `/mcp` and `/mcp/me` already
emit (`server/academy/mcp.mjs:89`, `server/academy/mcp-me.mjs:96`). Nothing turns those
lines into metrics. No probe or alert exists for Academy in mctl-gitops. No pod reports
which flags it runs with or whether its image carries the request fence. The image smoke
(`scripts/ci-image-smoke.sh`) never boots with `ACADEMY_MCP_AUTH=on`. The rollback
order is documented in `docs/mcp-oauth-request-fence.md:82-104`, but nothing makes
step 2 ("observe it off on every pod") observable.

This matters because the activation rule says `ACADEMY_MCP_AUTH` may be on only while
**every** pod runs a fence image (`docs/mcp-oauth-request-fence.md:82-87`). A rule nobody
can observe cannot be enforced. The proposal reuses the platform's existing monitoring:
Promtail's log-derived metrics stage, the existing blackbox-exporter, and VMRules with
their unit tests. It adds no service, no `/metrics` endpoint and no learner data to
telemetry. It changes two repos, each named per task.

## User stories

- AS the Academy owner I WANT alerts on `/mcp` and `/mcp/me` availability and error rates SO THAT a broken activation is noticed in minutes, not from a user report.
- AS the operator on duty I WANT every pod to report its `ACADEMY_MCP`, `ACADEMY_MCP_AUTH` and fence state SO THAT I can prove "off on every pod" before rolling the image back.
- AS a release reviewer I WANT CI to boot the real image with `ACADEMY_MCP_AUTH=on` SO THAT a broken PRM, AS metadata, challenge or token endpoint fails the PR and does not reach production.
- AS the operator on duty I WANT a written rollback runbook with owners and time budgets SO THAT a rollback follows the fence doc's order under pressure.
- AS a learner I WANT no answer, token, user id or IP in telemetry SO THAT observability does not become a privacy leak.

## Acceptance criteria (EARS)

Runtime self-report (mctl-academy):
- WHEN the server finishes booting THE SYSTEM SHALL write one JSON line `{"level":"info","msg":"academy_runtime",...}` carrying only: the image version, `mcp_on` (0|1), `mcp_auth_on` (0|1) and `fence` (0|1, meaning the image contains the #661 request fence).
- WHILE the process runs THE SYSTEM SHALL repeat that line every 60 seconds, so that a log-derived gauge stays fresh within Promtail's idle window.
- THE SYSTEM SHALL derive `mcp_on` and `mcp_auth_on` from the same exact-string checks the routes use (`process.env.ACADEMY_MCP === "on"`, `isMcpAuthEnabled`), never from a second parser.
- WHEN a connected-apps revocation hits SQLSTATE 40P01 or 40001 THE SYSTEM SHALL write one structured line `{"msg":"oauth_db_conflict","op":"revoke","code":<sqlstate>,"outcome":"retried"|"failed"}` with no user or client id.
- WHEN a fenced `/api/auth/oauth2/*` request answers 5xx, or redirects with `error=server_error`, THE SYSTEM SHALL write one structured line `{"msg":"oauth_fence_outcome","path":<relative path>,"outcome":"refused"}` without the query string, `Location` value, user or client id.
- THE SYSTEM SHALL NOT write any token, authorization code, `state`, query string, cookie, IP address, user id, client id, email or answer in any line this proposal adds.

Signals and alerts (mctl-gitops):
- THE SYSTEM SHALL derive Academy counters from existing log lines with the Promtail metrics stage in `bootstrap/templates/observability/loki.yaml`, scoped to `labs` pods whose name starts with `labs-mctl-academy-`.
- THE SYSTEM SHALL provide counters for `/mcp` and `/mcp/me` responses with status 401, 403, 429 and 5xx, for token-endpoint responses with status 429 and 5xx, for the `oauth_fence_outcome` and `oauth_db_conflict` lines, and for the rate limiter's `no cf-connecting-ip` warning. It SHALL also provide gauges `academy_runtime_mcp_on`, `academy_runtime_mcp_auth_on` and `academy_runtime_fence` per pod.
- THE SYSTEM SHALL probe `POST https://academy.mctl.ai/mcp` (`tools/list`) through the public host every 60 s. WHILE any pod reports `mcp_on=1` it SHALL alert when that probe fails for 5 minutes.
- THE SYSTEM SHALL probe `POST /mcp/me` without a token, expecting 401 with a `WWW-Authenticate` header naming `resource_metadata`, and `GET /.well-known/oauth-protected-resource/mcp/me`, every 60 s. WHILE any pod reports `mcp_auth_on=1` it SHALL alert when either fails for 5 minutes.
- IF any pod reports `mcp_auth_on=1` while the number of running Academy pods is greater than the number of pods reporting `fence=1` THEN THE SYSTEM SHALL raise a critical alert within 2 minutes.
- IF, once at least one pod has ever reported `academy_runtime` (the arming guard), running Academy pods do not all report a fresh `academy_runtime` line for 10 minutes THEN THE SYSTEM SHALL raise a warning, because flag state on those pods is unknown, which is not the same as off. Removing the arming guard SHALL be listed as an activation precondition.
- IF the pods disagree on `mcp_auth_on` for more than 10 minutes THEN THE SYSTEM SHALL raise a warning.
- WHILE both flags are off on every pod THE SYSTEM SHALL keep every MCP availability and rate alert silent.
- THE SYSTEM SHALL keep thresholds in the VMRule file and cover each alert by a `vm-rules/tests/*_test.yaml` unit test with synthetic series.
- THE SYSTEM SHALL NOT put personal data, GitHub logins or principal ids in any mctl-gitops file this proposal adds.

AUTH-on image smoke (mctl-academy):
- WHEN CI runs `scripts/ci-image-smoke.sh` THE SYSTEM SHALL boot a third container with `ACADEMY_MCP=on`, `ACADEMY_MCP_AUTH=on` and same-origin synthetic `https://academy.ci.invalid` URLs.
- WHEN that container is up THE SYSTEM SHALL assert:
  - PRM 200 with the canonical `resource`;
  - AS metadata 200 with the expected `issuer`, a `token_endpoint`, `S256` only and no `registration_endpoint`;
  - `POST /mcp/me` without a token answers 401 with the `WWW-Authenticate` challenge;
  - the token endpoint answers a bogus grant with a 4xx JSON error, never 404 or 5xx;
  - `POST /api/auth/oauth2/register` is refused;
  - zero rows in `"oauthClient"`;
  - anonymous `tools/list` still returns exactly `academy_catalog` and `academy_course`;
  - one `academy_runtime` line reports `mcp_auth_on:1` and `fence:1`.
- IF any assertion fails THEN THE SYSTEM SHALL exit non-zero and print the container log tail, as the existing boots do.

Runbook (mctl-academy):
- THE SYSTEM SHALL document in `docs/mcp-release-runbook.md` the order flag off, then observe off on every pod, then earlier image, with the schema left in place. It SHALL say who does each step, how each step is verified (query or tool), and the time budget for each.

## Out of scope

- Turning `ACADEMY_MCP` or `ACADEMY_MCP_AUTH` on anywhere, merging, releasing, deploying, or any production, migration or flag change. This proposal only specifies work. Its implementer opens PRs and nothing more.
- Registering any OAuth client, creating a real account, or any marketplace submission.
- A `/metrics` endpoint, an OpenTelemetry SDK, or a new monitoring service.
- Moving the in-memory rate limiters to a shared store.
- PR #667 and PR #668, which are owned elsewhere.
- The `53300 too many connections` errors seen in production logs on 2026-12-01. They are recorded below as a readiness risk, not fixed here.

## Open questions

- Fence refusals are only partly observable. A stale write the database skips silently, and that answers with the redirect back to the consent page, looks identical to a normal redirect at the HTTP layer. The proposed `oauth_fence_outcome` line counts the 5xx and `error=server_error` outcomes only. Is that subset sufficient, or does the owner want a database-side counter (for example a `RAISE NOTICE` surfaced through the pool)? Assumed: the subset is enough for W1b.
- Alert routing. Proposed: the `severity` labels used by the existing vm-rules, and Telegram routing like seerrsense (`bootstrap/templates/observability/monitoring.yaml`). The owner should confirm whether Academy alerts page or only notify.
- Thresholds are first estimates for a single-replica service with no MCP traffic yet. They should be reviewed after the first week of activation.
- The pod's reported image (`sha256:219637d6...`) differs from `values.yaml`'s `image.digest` (`sha256:db274420...`). This is probably image ID versus manifest digest, but it was not verified. The fence check therefore relies on the pod's self-report (`fence=1`), not on digest matching.
- `mctl_deploy_service action=deploy` has erased the `env:` block on a tag bump (CLAUDE.md). That loss fails safe (flags off), but it would silently deactivate MCP. Should the runbook require re-checking flags after every tag bump? Assumed: yes, and the heartbeat makes that visible.

## Amendment 2026-12-02

Open question 4 (pod image vs `values.yaml` digest) is resolved by evidence (design.md amendment
item 3). Open question 5 is answered by requiring the per-pod flag check after every tag bump
(item 4). No alert activation, flag change, release or deploy is authorized by this proposal.
