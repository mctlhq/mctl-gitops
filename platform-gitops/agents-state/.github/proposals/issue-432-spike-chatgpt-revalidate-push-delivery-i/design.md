# Design: issue-432-spike-chatgpt-revalidate-push-delivery-i

## Priority amendment — Track A before Track B (2026-12-03)

The existing design describes conditional **Track B**, not the first implementation commitment. The original native leg A is B-Chat and leg B is B-Work; all original native protocol/SSRF/auth/verdict invariants remain. Before creating debug-server code, research the supported Automations delivery path and submit a docs-only report PR. Gate B as defined below is required before proceeding with native debug-server code; the original live enablement gate remains separate.

Track A uses no new service. Map the official OpenAI Tasks/Automations and MCP Events source snapshots to the account capabilities and distinguish schedule/event admission, task execution surface, result destination, conversation binding and UI notification. The 2026-12-03 00:52 CET Android observation is operator evidence of a task result in the ongoing conversation, not proof of arbitrary binding or external push. Use a matrix with separate rows for A0 (scheduled positive control), A1 (Monitoring), A2 (GitHub external trigger), A3 (custom MCP external trigger) and B-Chat/B-Work (native protocol). Each A row requires a distinct nonce, timestamp, redacted task/event IDs, privately checked before/after conversation identity, execution surface if observable, visible assistant turn, trigger type and slots/polling cost. A2/A3 additionally require no timer/polling or user action at delivery. Record notification-only, new task chat, Work target, unsupported route and unknown separately. If the official route is unavailable, do not emulate it via private APIs or Playwright.

The first PR prepares the evidence matrix, source pins and synthetic runbook only. No new automation, slot consumption, modification of existing tasks, live event, production data, code or deployment without its separate owner gate. A0–A3 live tests have their own explicit owner opt-in and cleanup of only the new synthetic test task. Track A verdicts are independent from the native classifier. If A2/A3 is supported, compare a reference-only WorkItem/DevLoop/GitHub/CI event route with #457, without integrating or retiring watchers. Preserve #300. If A2/A3 are blocked or inconclusive, the original native debug-server design remains available after the separate decision.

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

The earlier research-only #432 proposal (Scout over Work plus Voice) is superseded. #300 is cited and unchanged.

## Current state

### This repository (`mctlhq/.github` @ `a35d84e`)

- Spike conventions:
  - `roadmap/schemas/spike-definition.schema.json` requires `title`, `question`, `lifecycle` (`proposed|parked|active|decided|archived`), `github.issue` and `outcomes` (at least 2). See `roadmap/spikes/commercial-f1-seller-payments.yaml` for the shape: `execution.devloop: true`, `evidence.report`.
  - Report style, with evidence tags and the rule "`unknown (not observed)` is never read as absent": `docs/spikes/commercial-f1-seller-payments.md`.
  - The Spikes index is in `AGENTS.md`.
- Go reference models with their own module:
  - `docs/spikes/mcp-gateway-g0/go.mod` is `go 1.22`, stdlib.
  - `docs/spikes/automation-control-plane/` is run by `.github/workflows/workflow-tests.yml` with `go vet ./... && go test -race ./...`.
  - That workflow's `paths:` lists each spike directory explicitly, so a new directory must be added in both the `pull_request` and the `push` filters.
- Events contract:
  - `events/README.md` and `events/schemas/event-envelope.v1.schema.json` define the internal Valkey Streams envelope (`mctl:events:{telegram,github,synthetic,audit}`).
  - This spike does not use or change that contract. `test.ping` is an MCP Events payload between the debug server and ChatGPT only. It never enters `mctl:events:*`.
- `docs/spikes/automation-control-plane.md:326-327`: "ChatGPT same-chat push is `unknown`, tracked in mctlhq/.github#300, and is not an acceptance dependency." This spike will make the statement dated and observed. The report links to it without editing it.
- `docs/spikes/mcp-events-sep-3415.md` (#377) is not on `main`: `grep` for `3415` or `ext-events` in the clone returns nothing. The SEP-3415 profile is therefore pinned directly from `modelcontextprotocol/ext-events`, not from a local report.
- `.github/ISSUE_TEMPLATE/spike.yml`: the `Source/Question/Outcomes/Lifecycle/Related/Why mctl` body and the labels `spike:scout` and `agents:intake`. No new spike issue is created by this proposal. #432 itself is the spike.

### Prior proposals (mctl-gitops `agents-state/.github/proposals/`)

- `issue-300-spike-events-push-github-events-into-exi/.status.yaml`: `status: accepted`, approved by `mashkovd` on 2026-11-02, `blocked.code: execution-unauthorized`. It is historical, and its grant is not reused.
- `issue-432-spike-chatgpt-revalidate-push-delivery-i/.status.yaml`: `status: proposed`, dated 2026-11-27, with no `approval` block. Its research-only design (`docs/spikes/chatgpt-scout-push.md`, Scout `scout.digest.ready`, verdict `PROPOSE_OFFICIAL_WORK_VOICE_PILOT`) is dropped by the revised issue. This proposal replaces that content. None of its Scout, mctl-api or Valkey slices carry over.

### Deployed state checked

- `[MCP] mctl_list_services(labs)`, 2026-11-29: 25 services, `complete: true`.
  - No MCP Events or debug MCP server exists.
  - Hosts follow `labs-<service>.mctl.ai` (for example `labs-genai-leader.mctl.ai`).
  - `mctl-getmatch` is deployed at `gm.mctl.ai` and is not touched.
- `[MCP] mctl_list_previews(labs)`: `labs-preview` namespace present, 0 previews.
- `[MCP] mctl_get_resource_usage(labs)`:
  - requests.memory 5440Mi of 7Gi;
  - requests.cpu 2800m of 4;
  - pods 24 of 30;
  - services 25 of 25.

  The services quota is full. A new catalogue service needs one Service slot, so this is a risk, handled below.
- `[GITOPS] tenants/labs/values.yaml`:
  - `networking.allowInternetEgress: true`, so outbound HTTPS to ChatGPT callbacks is possible;
  - `podSecurityLevel: "restricted"`;
  - `limitRange.defaultRequest` 50m and 128Mi;
  - `preview.quotas.requests.memory: "256Mi"`.
- `[GITOPS] services/labs/projects-mcp/values.yaml`: an existing MCP server that relies on Cloudflare Access as its OAuth authorization server (`infrastructure/cloudflare/account/projects-mcp.tf`). Reusing that pattern would need Cloudflare and Terraform changes, which are rejected below.
- `[MCP] mctl_get_repo_binding(mctlhq/.github)`: **refused** ("outside the investigate scope of this agent run"). Whether `.github` is bound or buildable for `labs` is unknown (not observed). See Open questions in requirements.md.
- Not observed, and recorded as unknown rather than absent:
  - the owner's ChatGPT plan and rollout;
  - whether MCP Events or Work is enabled on the account;
  - the current text of the OpenAI MCP Events page (the implementer re-pins it);
  - the OpenAI callback source hosts;
  - mctl-api's OAuth redirect allowlist (not re-read; cited from the earlier #432 proposal).

## Proposed solution — conditional Track B (requires Gate B)

### Artifacts (implementer PR in `mctlhq/.github`)

```
roadmap/spikes/chatgpt-mcp-events-live.yaml       SpikeDefinition, lifecycle proposed, 4 Chat outcomes
docs/spikes/chatgpt-mcp-events-live.md            report: scope, sources, security, runbook, matrix, verdict
docs/spikes/chatgpt-mcp-events-live/
  go.mod                                          module mctl.ai/spikes/chatgptmcpevents, go 1.22, stdlib only
  SOURCES.md                                      pinned URLs, retrieval date, sha256 of fetched text, field table per profile
  Dockerfile                                      distroless/static, nonroot uid 65532, read-only rootfs
  cmd/debugserver/main.go                         wiring, env config, EXPIRES_AT enforcement
  internal/oauth/       single-owner OAuth 2.1 AS (metadata, DCR, authorize+PKCE, token)
  internal/mcp/         JSON-RPC over Streamable HTTP POST: initialize, server/discover, tools/list (debug_status)
  internal/events/      Profile interface; profile_openai.go; profile_sep3415.go; registry, quotas, revoke
  internal/callback/    URL validation, allowlist, resolver + public-IP check, pinned-IP dialer, no redirects
  internal/sign/        per-profile signature and challenge functions
  internal/owner/       /owner/emit, /owner/subscriptions, /owner/revoke, /owner/teardown
  internal/logx/        structured JSONL, redaction (HMAC handles, host-only URLs), stage names
  internal/verdict/     Classify(chat, work LegEvidence) -> (ChatVerdict, WorkVerdict, reason)
  refclient/            reference MCP client + mock HTTPS callback (httptest.NewTLSServer) used by tests and step 1
  fixtures/wire/        sanitized JSONL wire transcripts per profile, produced by tests
  evidence/             live-evidence template (redacted); filled only after the live run
  RUNBOOK.md            enablement, live matrix, emit, teardown
.github/workflows/workflow-tests.yml               + paths + setup-go + `go vet ./... && go test -race ./...`
AGENTS.md                                          + Spikes index line
```

The code lives in `.github` next to the report. That repository is where every other spike reference model lives, and `workflow-tests.yml` already runs Go spike modules. No existing debug repo covers MCP Events, as the inventory above shows. The server uses the stdlib only, so there are no dependencies to audit.

### Protocol profiles (never mixed)

The `Profile` interface defines these operations:
- `Capability()`;
- `ParseSubscribe(req)`;
- `Challenge(sub)` and `VerifyChallengeResponse`;
- `SignDelivery(sub, body)`;
- `DeliveryEnvelope(evt)`;
- `ParseUnsubscribe`;
- `ErrorCode(kind)`.

There are two profiles:

- `openai-webhook` (primary). It follows https://developers.openai.com/plugins/build/mcp-events, fetched and hashed on implementation day. The capability key, subscribe method and params, challenge shape, signature headers, `eventId` header mapping and error codes are copied verbatim into `SOURCES.md`. The earlier #432 read reported `webhook-id = eventId`, capability key `events` and `CallbackEndpointError -32015`. These are re-verified, not assumed.
- `sep3415` (optional, second run). It follows `modelcontextprotocol/ext-events` `specification/beta/events/events.mdx`, pinned by commit SHA. It is activated only when initialize negotiates a revision listed as compatible in `SOURCES.md`. Otherwise it returns an initialize error.

Each server instance runs one profile, set by `EVENTS_PROFILE`. Parsers are strict: unknown or other-profile fields cause a protocol error, logged as stage `profile_mismatch`. `SOURCES.md` contains a side-by-side field table. Divergences are listed and never reconciled in code. Poll and SSE methods are not registered.

### Flow

```
Owner (ChatGPT, manual)         debug server (labs pod)                 ChatGPT backend
 connect plugin --------------> /.well-known/oauth-* , /register (DCR, redirect allowlist)
 sign in (owner passphrase) --> /authorize (PKCE S256) -> /token (opaque, 1h, in-memory)
 [registration]  <------------- initialize / server/discover / events/list: [test.ping]   (stage: discovery)
 chat A: "subscribe test.ping"   events/subscribe {callback, client secret} <------------ (stage: subscribe)
                                 validate callback -> challenge -> verified -> active ----> (stage: callback_verify)
 turn ends
 operator: POST /owner/emit {sub_handle, Idempotency-Key}  (OWNER_EMIT_TOKEN)
                                 eventId,nonce -> signed POST via pinned IP --------------> (stage: deliver, attempt n)
 owner observes chat A: new assistant turn with nonce? same conversation id? no gesture?
 chat A: unsubscribe  ---------> events/unsubscribe -> revoked; no new attempts ---------- (stage: unsubscribe)
 operator: POST /owner/teardown; mctl_retire_service
```

Leg B (Work) repeats the flow with its own subscription and nonce.

### Security controls

| Threat | Control |
|---|---|
| Anonymous or third-party subscription | MCP requires an OAuth bearer from the embedded authorization server. `/authorize` requires `OWNER_PASSPHRASE` (Vault, constant-time compare, 5 attempts then a 15 min lockout). DCR accepts only redirect URIs matching `OAUTH_REDIRECT_ALLOWLIST`. |
| Emit by anyone but the operator | `/owner/*` requires a separate `OWNER_EMIT_TOKEN`. It is not in discovery, and MCP tokens are refused there. |
| SSRF and DNS rebinding through the callback | `https` and port 443 only. The host must be in `CALLBACK_HOST_ALLOWLIST` (empty means refuse all). Addresses are resolved once, and loopback, private, link-local, CGNAT, ULA, multicast and metadata (169.254.169.254) addresses are rejected. The dialer connects to the pinned IP with SNI and certificate verification for the host. `CheckRedirect` returns an error. Timeouts are 5 s and 10 s, and at most 4 KiB of the body is read. |
| Forged or replayed deliveries | The profile signature uses the client-supplied secret. Timestamps are in the signature. `eventId` is stable per logical emit. |
| Duplicate emits | `Idempotency-Key` gives the same `eventId` and no new event. A deliberate duplicate test (`duplicate_of`) resends an identical `eventId` and body. |
| Runaway delivery | At most 4 subscriptions, at most 10 emits each, at most 3 retries (1 s, 4 s, 16 s, only on timeout or 5xx), and one worker per subscription. |
| Lingering state | In-memory only. Subscription TTL is at most 24 h. At `EXPIRES_AT`, every route except `/healthz` returns 410 and state is wiped. `/owner/teardown` revokes and wipes. Pod deletion removes everything. |
| Revocation race | Revoke sets the state under the subscription mutex. The worker checks the state before each attempt, so no attempt starts after revoke. An attempt already on the wire is logged `in_flight_at_revoke`. |
| Log leakage | Logs carry stage, profile, a redacted handle `HMAC(LOG_KEY,id)[:12]`, the callback scheme and host only, HTTP status, latency, attempt number and protocol metadata (method, revision, capability keys). There are no bodies, secrets, tokens, full URLs or full nonces. A test greps the log for injected secret strings. |
| Prompt content | The payload is synthetic only: `eventId`, `nonce`, `emittedAt`, `profile`. |

### Hosting (live phase, after the enablement decision)

- Primary: a labs catalogue service named `mcp-events-debug`, onboarded with `mctl_deploy_service` with these settings:
  - `action=onboard`, `team_name=labs`;
  - `dockerfile_repo=mctlhq/.github`, `dockerfile_path=docs/spikes/chatgpt-mcp-events-live/Dockerfile`;
  - a spike tag, `port=8080`, `health_check_path=/healthz`.

  Secrets are passed through `secret_env_vars`, so they live in Vault and are never echoed. They are `OWNER_PASSPHRASE`, `OWNER_EMIT_TOKEN` and `LOG_KEY`, each 256-bit random and generated by the operator. Plain env vars are `EVENTS_PROFILE`, `PUBLIC_URL=https://labs-mcp-events-debug.mctl.ai`, `EXPIRES_AT` (at most deploy time plus 24 h), `CALLBACK_HOST_ALLOWLIST` and `OAUTH_REDIRECT_ALLOWLIST`. Resources are requests of 50m CPU and 64Mi memory and limits of 200m and 128Mi, with 1 replica. The service gets the auto domain only: no custom domain, database or PVC.

  This is chosen over a preview because previews (`mctl_create_preview`) need an existing service. `mctl_deploy_plan` grants refuse intents that change env or secrets (`deploy_apply_not_reproducible`), and this server needs owner secrets.
- Lifetime: the app enforces `EXPIRES_AT`. The runbook retires the service with `mctl_retire_service`, which removes the gitops manifests, Vault secrets, Argo CD app and Kubernetes resources, within the same 24 h window.
- Fallback A: if `.github` cannot be built for `labs`, mirror the directory at the merged SHA into a new private repo `mctlhq/mcp-events-debug` and onboard from there. The repo is archived after teardown.
- Fallback B: the operator runs the binary on a workstation behind an ephemeral HTTPS tunnel. This leaves no platform footprint, but the hostname is not controlled and ChatGPT may not accept it. It is used only if both labs paths are blocked, and the hostname is recorded.
- Budget: $0 model spend and $0 new plan. One pod of at most 128Mi for at most 24 h, on the owner's existing ChatGPT plan.

### Live runbook (`RUNBOOK.md`)

1. **Offline proof.** Run `go test -race ./...`. The reference client and the mock TLS callback cover both profiles: challenge, signed delivery, duplicate, revoke, expiry and every SSRF case. Commit the sanitized `fixtures/wire/*.jsonl` and `SOURCES.md`.
2. **Enable.** The owner records the enablement decision on #432. The operator onboards the service and checks `/healthz`, the OAuth metadata and `debug_status` with `refclient` against the public URL. The operator records the endpoint and the `EXPIRES_AT`.
3. **Leg A, Chat.** The owner connects the plugin manually, with approval settings recorded. The owner opens an ordinary chat (not Work, not a dot) and records the conversation ID privately. The owner asks for a native `test.ping` subscription, with no Scheduled task and no polling. The operator records whether discovery happened at registration, whether subscribe arrived, the callback verification result, and any UI unavailability.
4. **Leg B, Work control.** Same plugin, event and auth, in a new Work conversation, with a distinct subscription.
5. **Emit.** After each original turn has ended, the operator emits one event per subscription. The record covers:
   - callback challenge and verification;
   - signed POST status and time;
   - UI evidence: a new assistant turn with the nonce, the conversation ID before and after, no user message, no timer or slot.

   Optional extra legs: browser closed and reopened, with a new nonce; and Android Voice in the same thread, after the core result.
6. **Duplicate and revoke.** Re-emit `duplicate_of` the same `eventId` and record whether a second turn appears. Unsubscribe from the chat, then emit, and confirm no attempt (or `in_flight_at_revoke`).
7. **Teardown.** Run `/owner/teardown`, then `mctl_retire_service(labs, mcp-events-debug)`. Verify the service is gone with `mctl_list_services`. Record the timestamps.

### Verdict rule (`internal/verdict`)

A `LegEvidence` record holds:
- `Stage` reached: `none`, `connected`, `discovered`, `subscribed`, `verified`, `delivered_2xx` or `turn_observed`;
- `SameConversation` and `NonceInTurn`;
- `UserGesture` and `PollingOrSlot`;
- `SurfaceIsStandardChat`;
- `SecurityOrAccountBlock`.

Pass means `turn_observed`, `NonceInTurn`, `SameConversation`, no gesture and no polling or slot. For leg A, pass also requires `SurfaceIsStandardChat`.

The Chat verdict is decided in this order:
1. Leg A blocked for security or account reasons: `BLOCKED_ACCOUNT_OR_SECURITY`.
2. Leg A pass: `PASS_SAME_CHAT_NATIVE_PUSH`.
3. Work not pass: `INCONCLUSIVE_CONTROL_FAILED`.
4. Otherwise: `NOT_OBSERVED_STANDARD_CHAT`, with A's last stage.

The Work verdict is `PASS_WORK_NATIVE_PUSH`, `NOT_OBSERVED_WORK` or `BLOCKED_ACCOUNT_OR_SECURITY`. The report's dated matrix (rows: Chat and Work; columns: each stage, plus date, surface, build, plan and settings) is filled from the evidence files. Every cell is `not-run` until the live run, and each verdict is scoped to that account and date.

## Alternatives

1. **Reuse Cloudflare Access as the OAuth server (the `projects-mcp` pattern).** Dropped. It needs new Terraform in `infrastructure/cloudflare/account/` and an Access app, which is shared infrastructure the issue forbids. It also adds a second system to diagnose when a leg fails.
2. **Add the Events capability to mctl-api or the #377 adapter.** Dropped. The issue forbids any change to mctl-api, the event bus or consumers. A production adapter would also couple the experiment to production ACLs and tenancy.
3. **Ephemeral preview through `mctl_create_preview` or the `mctl_deploy_plan` grant flow.** Dropped as the primary. Previews require an already onboarded component, and the grant flow refuses intents that change env or secrets. It is kept as an option if the platform gains a secret-capable preview path.
4. **Python stdlib server.** Viable, but Go matches the existing Go spike modules, gives `-race` coverage of the revoke and in-flight semantics, and yields a static nonroot image for `podSecurityLevel: restricted`.

## Platform impact

- **Migrations:** none. No schema, stream, ACL or mctl-api change.
- **Repository:** new docs, a Go module and a workflow-test step. The existing tests are unaffected. The roadmap validator must accept the new SpikeDefinition (`roadmap-validate.yml`).
- **Runtime:** none until the enablement decision. During the live phase there is one labs pod of at most 128Mi for at most 24 h, with internet egress already allowed in labs.
- **Risks and mitigations:**
  - P1. The labs `services` quota is at 25 of 25. Onboarding needs a slot. The runbook's enablement step checks `mctl_get_resource_usage`. If the quota is full, use fallback A or B, or have the owner temporarily raise the quota through a separate gitops PR outside this spike. That decision is recorded.
  - P1. A Chat failure may be misread as non-support. The Work control and the verdict rule enforce `INCONCLUSIVE_CONTROL_FAILED`.
  - P1. The SSRF relay risk is handled by the allowlist, pinned-IP dialing, no redirects and fail-closed empty lists, all covered by tests.
  - P2. The docs may drift between pinning and the live run. Re-fetch on the run day. A hash mismatch blocks the run until `SOURCES.md` is updated.
  - P2. ChatGPT may reject the embedded authorization server's auth shape. The result is recorded as `BLOCKED_ACCOUNT_OR_SECURITY` with the last stage, and there is no workaround by evasion.
  - P3. A tag in `.github` for the build. Use the spike-scoped name `spike-chatgpt-mcp-events-live-v0.1.0` and delete it after teardown.
