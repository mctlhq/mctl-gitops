# Tasks: issue-432-spike-chatgpt-revalidate-push-delivery-i

## Priority amendment — mandatory execution order (2026-12-03)

The existing numbered tasks 1–13 and tests T1–T11 are conditional **Track B** (native MCP Events) work; native legs A/B in those tasks mean B-Chat/B-Work. Gate A authorizes only Track A research/docs. All numbered native tasks 1–9 require Gate B, and tasks 10–13 also require Gate Live (original Gate 1).

- [ ] A-R1. Pin current official OpenAI Tasks/Automations and MCP Events sources (URL/date/hash where available). Map scheduled vs external event-triggered tasks, creation/execution/destination surfaces, same-thread versus arbitrary-chat binding, UI notification, supported APIs/event sources, slot/permission/polling constraints and evidence gaps.
- [ ] A-R2. Add the operator-reported Android observation of 2026-12-03 00:52 CET to the existing report path; no private screenshots/transcript, no inference of execution mode or verified conversation ID. Prepare distinct A0 scheduled control, A1 Monitoring, A2 GitHub and A3 custom MCP external-trigger synthetic runbooks, including nonce, redacted identifiers, timestamps, before/after conversation identity, execution surface, visible assistant turn, slot/polling cost and cleanup. A2/A3 are conditional on supported capabilities; no private APIs, browser automation or workaround.
- [ ] A-R3. Publish docs-only PR with dated matrix, separate verdicts for scheduled delivery, external same-chat delivery, arbitrary-chat binding and native push; preserve #300 and assess implications for #457/remote#194. Do not mark any unrun test PASS. Independent review and explicit owner decision on next slice; no new debug endpoint, server code, CI change, registration, task or live event in this PR.
- [ ] A0–A3 operator tests (optional, **separate owner opt-in** before any task slot or event): use new synthetic test tasks only, do not modify existing automations; check same conversation and visible turn, classify notification/new-chat/Work separately; A2/A3 require external event without timer/polling or user gesture. Clean up test task/subscription and record evidence. If blocked, report exact stage instead of substituting another surface.
- [ ] Gate A→B: stop after Track A report; record outcome/deferral and obtain Gate B through a new digest-bound human grant as defined below. All original Track B tasks remain blocked until Gate B; Gate Live is separately required for deployment. No production integrations or watcher retirement.

### Authorization boundaries

Gate A (initial fresh digest-bound approval on the DevLoop decide page) authorizes only the Track A research/docs deliverable. Stop after that deliverable and review; do not continue to native implementation automatically. Gate B requires a separately reviewed, Track-B-scoped proposal/digest and a fresh human grant decided on the DevLoop decide page through the normal lifecycle after Track A review. Record Track A result/deferral and the decision to proceed in the review record; no reuse of Gate A's grant, chat GO, issue comment, or .status.yaml edit as authorization. If the current DevLoop cannot park again for a separate grant, stop it at the Track A boundary and use a separately authorized successor work item/DevLoop through the standard process; do not bypass the gate. Gate Live (the original Gate 1) is a separate recorded owner enablement for deploying and running the native matrix, after Gate B code review. Track A live tests have separate explicit opt-in, not implied by Gate A or Gate B.

### Track A test matrix and binding controls

| ID | Trigger | Qualification |
|---|---|---|
| A0 | Scheduled timer / one-shot or daily | Positive control; timer is expected, not event push. |
| A1 | Monitoring | Characterize actual trigger cadence/condition, slot cost and delivery. UI label alone is not proof of a webhook or absence of polling. |
| A2 | Official GitHub event-triggered automation | Only an officially supported path; no timer/polling or user gesture at delivery. |
| A3 | Official custom MCP event-triggered automation | Only if an officially supported automation path exists; no timer/polling or user gesture at delivery. Distinct from native protocol Track B. |
| B-Work / B0 | Native MCP event → Work | Original positive control. |
| B-Chat / B1 | Native MCP event → ordinary Chat | Original no-slot/no-polling native acceptance. |

For each A row, record separate binding variants: C0 = the originating conversation where the test task is created, C1 = a different pre-existing ordinary Chat created before the test task and explicitly selected through a supported mechanism. For C1 record privately the distinct creation and target conversation IDs before task creation and the target ID after delivery; only a nonce-bearing new assistant turn in that target qualifies. A new task-owned chat, Work destination, notification alone, or delivery only to C0 does not prove C1. If a supported selector/binding is unavailable, record the last stage, source and BLOCKED / NOT_SUPPORTED (only with affirmative evidence) or INCONCLUSIVE; do not invent a binding or use private APIs. Record creation surface, execution surface (unknown if not observable), destination surface, trigger type, scheduler/slot use, timestamps and redacted correlation IDs separately. No existing task changes. Every live variant requires separate owner opt-in and cleanup; use one synthetic task at a time where feasible.

The 2026-12-03 Grok Bot task UI shows “Monitoring”; its 00:52 CET result is A1 operator evidence only, not a verified timer A0, C1, external push, execution mode or formal PASS. A0 still requires a synthetic timer control. Report A0/A1/A2/A3 and C0/C1 separately; do not infer any other row from A1 or B-Work. For A2/A3 distinguish event admission and delivery to the task from delivery to the target chat; an accepted webhook or task execution alone is not PASS.

## Conditional Track B tasks — Gate B required before tasks 1–9

Tasks 1–9 are code and docs only, with no deployment.

- [ ] 1. Pin sources. Fetch https://developers.openai.com/plugins/build/mcp-events and `modelcontextprotocol/ext-events` `specification/beta/events/events.mdx` at a commit SHA. Write `docs/spikes/chatgpt-mcp-events-live/SOURCES.md` with:
  - URLs, retrieval date and the sha256 of the fetched text;
  - a per-profile field table: capability key, methods, subscribe params, challenge, signature headers, eventId mapping, error codes, revision negotiation;
  - documented callback source hosts, or `unknown (not observed)`.

  DoD: every field used in code cites a row in the table, and divergences are listed explicitly.
- [ ] 2. Go module skeleton (depends on 1). Create `go.mod` (`go 1.22`, stdlib only), `cmd/debugserver`, env config and `EXPIRES_AT` enforcement. Startup refuses an `EXPIRES_AT` more than 24 h ahead or a missing secret. DoD: `go vet` is clean, and after expiry every route except `/healthz` returns 410 and state is wiped.
- [ ] 3. `internal/logx`. Write JSONL stage logs with HMAC-redacted handles and nonces and host-only URLs. DoD: there is a closed stage list (`initialize`, `server_discover`, `events_list`, `subscribe`, `callback_verify`, `deliver`, `unsubscribe`, `profile_mismatch`, `revoke`, `teardown`), and a redaction unit test.
- [ ] 4. `internal/oauth` (depends on 2). Build the single-owner authorization server:
  - protected-resource and authorization-server metadata;
  - DCR restricted to `OAUTH_REDIRECT_ALLOWLIST`;
  - `/authorize` with PKCE S256 and the owner passphrase (constant-time compare, lockout);
  - `/token` issuing opaque 1 h tokens held in memory.

  DoD: unauthenticated MCP calls get 401 with `WWW-Authenticate`, and a disallowed redirect URI is refused.
- [ ] 5. `internal/mcp` plus `internal/events` profiles (depends on 1, 4).
  - Implement initialize, server/discover, `events/list` (only `test.ping`) and the read-only `debug_status`.
  - Implement `openai-webhook` first, then `sep3415` behind revision negotiation.
  - Parsers are strict and reject fields from the other profile.
  - There is no poll or SSE route.

  DoD: the wire fixtures for each profile are generated by tests and match `SOURCES.md`.
- [ ] 6. `internal/callback` plus `internal/sign` (depends on 5). Implement:
  - the https/443 rule, the allowlist (empty means refuse), resolve once, public-unicast filtering and a pinned-IP dialer with SNI;
  - no redirects, 5 s and 10 s timeouts and a 4 KiB body cap;
  - the profile challenge and signatures using the client-supplied secret.

  DoD: a subscription becomes active only after the challenge passes.
- [ ] 7. Registry, quotas and the owner API (depends on 6). Implement:
  - at most 4 subscriptions with TTL of at most 24 h and at most 10 emits each;
  - retries at 1 s, 4 s and 16 s, only on timeout or 5xx;
  - `Idempotency-Key` dedupe and `duplicate_of`;
  - linearized revoke with `in_flight_at_revoke`;
  - `/owner/emit|subscriptions|revoke|teardown` behind `OWNER_EMIT_TOKEN`, absent from discovery.

  DoD: the race tests pass.
- [ ] 8. `internal/verdict.Classify`, `refclient`, `Dockerfile` (distroless static, uid 65532), `RUNBOOK.md` and the `evidence/` template (depends on 7). DoD: `refclient` drives the full flow against a mock TLS callback, and the runbook covers enablement, legs A and B, emit, duplicate, revoke and teardown, with exact `mctl_deploy_service` and `mctl_retire_service` arguments.
- [ ] 9. Report and registration (depends on 8). Add:
  - `docs/spikes/chatgpt-mcp-events-live.md`, containing the scope, the #300 relationship (cited and unchanged), the security model, a dated Chat-vs-Work matrix with all cells `not-run`, and the verdict rule;
  - `roadmap/spikes/chatgpt-mcp-events-live.yaml`, with `lifecycle: proposed`, the 4 outcomes and no `decision`;
  - the `workflow-tests.yml` paths for both triggers, plus setup-go and `go vet ./... && go test -race ./...`;
  - the `AGENTS.md` Spikes line.

  Every commit carries the `Agent:` trailer. DoD: the roadmap validation and workflow tests pass in CI.

Gate Live (original Gate 1): the owner records an explicit enablement decision on #432, giving the profile, the hosting path, `EXPIRES_AT` and the callback and redirect allowlists. Tasks 10-13 are performed manually by the operator and owner.

- [ ] 10. Enable (depends on 9 and Gate Live).
  - Check the labs `services` quota with `mctl_get_resource_usage`. If it is full, apply the recorded fallback.
  - Onboard `labs/mcp-events-debug` with secrets passed through `secret_env_vars`.
  - Verify the deployment with `refclient` against `https://labs-mcp-events-debug.mctl.ai`.

  DoD: the endpoint and `EXPIRES_AT` are recorded in `evidence/`.
- [ ] 11. Live legs A (standard Chat) and B (Work control) (depends on 10). Follow RUNBOOK steps 3-5, with a distinct subscription and nonce per leg. Optional legs: browser closed and reopened, and Android Voice. DoD: each leg's `LegEvidence` is filled with date, surface, build, plan, settings, the last stage reached and a hashed conversation ID before and after.
- [ ] 12. Duplicate and revoke (depends on 11). DoD: the duplicate outcome and the post-unsubscribe absence of attempts (or `in_flight_at_revoke`) are recorded.
- [ ] 13. Teardown and verdict (depends on 12). Run `/owner/teardown` and `mctl_retire_service`, delete the spike tag, and update the report matrix. Record the Chat verdict and the Work verdict from `Classify`, scoped to the account and date. DoD: the service is absent from `mctl_list_services(labs)`, and the report PR is opened for owner review. Any Scout, Getmatch or production follow-up stays a separate decision.

## Tests

- [ ] T1. Profile isolation:
  - an `openai-webhook` server rejects a SEP-3415-only field or method, and the reverse;
  - `sep3415` refuses an incompatible revision;
  - no poll or SSE route exists (404).
- [ ] T2. Auth:
  - MCP without a bearer gets 401;
  - a wrong passphrase leads to lockout;
  - missing or plain PKCE is refused;
  - a DCR redirect outside the allowlist is refused;
  - an MCP token on `/owner/*` gets 403;
  - `/owner/*` is absent from discovery and metadata.
- [ ] T3. SSRF: each of these is refused, and refused with no outbound dial:
  - http scheme, a non-443 port, a host not on the allowlist, an empty allowlist;
  - a host resolving to 127/8, 10/8, 172.16/12, 192.168/16, 169.254/16, 100.64/10, ::1, fc00::/7 or IPv4-mapped forms;
  - a rebinding resolver whose second answer is private (the dial uses the pinned first answer);
  - a 302 response (not followed).
- [ ] T4. Challenge and signature: the subscription stays inactive on a wrong challenge response, and the delivery signature verifies with the client secret on the mock callback for each profile.
- [ ] T5. Delivery: there are 3 retries on 503 and none on 400, the same `eventId` is used across retries, and `Idempotency-Key` replay creates no new event.
- [ ] T6. Revocation: under `-race`, no attempt starts after unsubscribe returns, and an attempt in flight is logged `in_flight_at_revoke`.
- [ ] T7. Limits: the 5th subscription, the 11th emit, a TTL over 24 h, and any request after `EXPIRES_AT` (410, with state wiped) are all refused.
- [ ] T8. Log redaction: injected secrets, tokens, the full callback path and query, and full nonces never appear in the captured log, while the hashed handles do.
- [ ] T9. Payload: `test.ping` contains exactly `eventId`, `nonce`, `emittedAt` and `profile`.
- [ ] T10. `verdict.Classify` table tests:
  - a Chat pass;
  - Chat at `delivered_2xx` only, which is not a pass;
  - Chat passing on a non-standard surface, which is not a pass;
  - Work failed, giving `INCONCLUSIVE_CONTROL_FAILED`;
  - a security block, giving `BLOCKED_ACCOUNT_OR_SECURITY`;
  - Work passing and Chat stopping at `subscribed`, giving `NOT_OBSERVED_STANDARD_CHAT` with that stage;
  - a user gesture or a polling or slot flag, which is never a pass.
- [ ] T11. The repository's roadmap validator accepts `roadmap/spikes/chatgpt-mcp-events-live.yaml`, and the workflow-tests job runs the new module.

## Rollback

- Before Gate 1: revert the implementer PR. It is docs and an isolated Go module, and nothing is deployed.
- During the live phase: send `POST /owner/teardown`, which revokes every subscription and wipes state. Then run `mctl_retire_service(labs, mcp-events-debug)`, which removes the gitops manifests, Vault secrets, Argo CD app and pods, and delete the spike tag. The `EXPIRES_AT` 410 is the backstop if the operator is unavailable. In ChatGPT, the owner disconnects the test plugin.
- Fallback A: archive `mctlhq/mcp-events-debug`. Fallback B: stop the workstation process and the tunnel.
- No shared system was changed, so nothing else needs restoring. #300 and `automation-control-plane.md` are untouched.
