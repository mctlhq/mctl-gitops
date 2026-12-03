# Spike: live MCP Events compatibility in ChatGPT, standard Chat vs Work

## Priority amendment — owner direction 2026-12-03 (normative)

Track A (ChatGPT Automations) is the first research deliverable. Track B (native MCP Events) retains all original protocol, security, and no-polling/no-scheduler acceptance criteria below. The original native Chat/Work legs A/B are **B-Chat/B-Work** for the combined matrix. The statement below that the spike asks one question refers to Track B only.

- WHEN research starts THE SYSTEM SHALL first pin the official Automations/Tasks and MCP Events documentation (URL, retrieval date, revision/hash where available), map documented and observed capabilities, and produce the Track A evidence matrix and recommendation in the existing report. Distinguish task creation surface, execution mode, target conversation, notification, scheduled trigger and external event trigger. Assess supported arbitrary-existing-chat binding, conversation identity, supported APIs/UI, GitHub and generic MCP event sources, slot consumption, polling, permissions, latency and reliability; mark unknowns explicitly.
- Owner UI observation: Monitoring-labelled “Grok Bot — releases and regressions” result appeared at 00:52 CET on 2026-12-03 in the ongoing Android ChatGPT conversation, followed by manual continuation. This is operator-reported same-thread task-result evidence, not independently verified before/after conversation identity, execution mode, external-event delivery or arbitrary-chat binding. Do not publish transcript or screenshot.
- THE SYSTEM SHALL specify A0 (scheduled positive control), A1 (Monitoring), A2 (supported GitHub external event-triggered automation) and A3 (supported custom MCP external event-triggered automation) with synthetic nonces and separate owner authorization for task creation/slot consumption or live events. A2/A3 require no polling/timer or user gesture at delivery; record slot usage separately rather than equating a slot with polling. Never repurpose an existing automation. No private APIs, browser automation or credential extraction.
- Report scheduled same-chat delivery, external event-triggered same-chat delivery, arbitrary-existing-chat binding, and native MCP push as independent findings: OBSERVED | NOT_SUPPORTED (source-backed) | NOT_OBSERVED | BLOCKED | INCONCLUSIVE for Track A, retaining the original Track B verdict enum. A0/A1 are never A2/A3 or Track B PASS. A notification, Work destination or a new task chat is not a standard same-chat pass.
- **Ordering gate:** the first PR after fresh digest-bound approval is research/docs only (Track A, source pins, report, both runbooks and decision recommendation). Do not create the native debug server, new repo, SpikeDefinition registration or CI step until Gate B as defined below. The native artifacts listed below remain the conditional Track B deliverables. Even after that decision, deployment/live enablement is separately gated as originally specified. A proven A2/A3 path is evaluated with #457 before any browser fallback; no integration or watcher retirement is authorized. If Track A is unsupported or inconclusive, recommend the original independent Track B, not a substituted PASS.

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

### Authorization boundaries (normative)

Gate A (initial fresh digest-bound approval on the DevLoop decide page) authorizes only the Track A research/docs deliverable. Stop after that deliverable and review; do not continue to native implementation automatically. Gate B requires a separately reviewed, Track-B-scoped proposal/digest and a fresh human grant decided on the DevLoop decide page through the normal lifecycle after Track A review. Record Track A result/deferral and the decision to proceed in the review record; no reuse of Gate A's grant, chat GO, issue comment, or .status.yaml edit as authorization. If the current DevLoop cannot park again for a separate grant, stop it at the Track A boundary and use a separately authorized successor work item/DevLoop through the standard process; do not bypass the gate. Gate Live (the original Gate 1) is a separate recorded owner enablement for deploying and running the native matrix, after Gate B code review. Track A live tests have separate explicit opt-in, not implied by Gate A or Gate B.

## Context — conditional Track B

Issue mctlhq/.github#432 (revised 2026-11-27 and 2026-11-29) replaces its earlier research-only scope. The earlier proposal in `agents-state/.github/proposals/issue-432-*` is `status: proposed` and was never approved. The new scope is a live compatibility spike. It asks one question: can a server-generated MCP Event cause a new, visible assistant turn in the SAME existing, ordinary ChatGPT Chat conversation? The turn must arrive with no polling, no Scheduled or Automations slot, no user gesture at delivery time, and no switch to Work.

A Work chat is a positive control, not a substitute. The answer must come from a real A/B test on the owner's account. The test uses an isolated, ephemeral MCP Events debug server that emits exactly one synthetic event type, `test.ping`. The #300 Gate A verdict (`NOT_SUPPORTED_IN_STANDARD_CHAT`, 2026-11-02, Plus account) stays as historical evidence. It is cited and never modified.

This matters because every earlier conclusion was drawn from documentation. On 2026-11-27, the first-party page https://developers.openai.com/plugins/build/mcp-events named Work chats, desktop with Cloud, and dots as the surfaces, and it did not mention standard Chat. Nobody has yet observed a real subscription and webhook delivery from a server MCTL controls. A dated, reproducible observation decides whether future Scout or voice work (mctlhq/mctl-agents#797) can target ordinary Chat at all. That work is separate.

## User stories

- AS the platform owner I WANT to subscribe an ordinary ChatGPT chat to a synthetic `test.ping` event and then see a new assistant turn appear in that same chat SO THAT I know from my own account whether native push into standard Chat works today.
- AS the platform owner I WANT the same test run in a Work chat as a positive control SO THAT a Chat failure is not mistaken for missing support when the real cause is protocol, auth or rollout.
- AS a security reviewer I WANT the debug server to be owner-only, ephemeral and fail-closed on callback security SO THAT it cannot become an SSRF relay, an anonymous subscription endpoint or a data leak.
- AS a reviewer I WANT pinned protocol sources, sanitized wire fixtures and a deterministic verdict rule SO THAT the published verdict can be reproduced and is not an opinion.
- AS an operator I WANT an exact enablement, emit and teardown runbook with a hard lifetime SO THAT nothing outlives the test and no subscription data remains.

## Acceptance criteria (EARS)

Artifacts and process
- WHEN the Gate B-authorized implementer delivers the conditional native scope THE SYSTEM SHALL add these artifacts to `mctlhq/.github`:
  - the report `docs/spikes/chatgpt-mcp-events-live.md`;
  - the SpikeDefinition `roadmap/spikes/chatgpt-mcp-events-live.yaml`, with `lifecycle: proposed`, issue `#432`, outcomes `PASS_SAME_CHAT_NATIVE_PUSH`, `NOT_OBSERVED_STANDARD_CHAT`, `INCONCLUSIVE_CONTROL_FAILED` and `BLOCKED_ACCOUNT_OR_SECURITY`, and no `decision` block;
  - a stdlib Go debug server with tests under `docs/spikes/chatgpt-mcp-events-live/`;
  - a step in `.github/workflows/workflow-tests.yml`;
  - a Spikes index line in `AGENTS.md`.
- WHILE Gate B is not approved through its separate fresh digest-bound human decision on the DevLoop decide page THE SYSTEM SHALL NOT implement or build the native server; Gate Live separately controls deployment and live runs. Neither the earlier research-only grant nor #300's approval SHALL be reused.
- WHILE the implementer PR is open or merged THE SYSTEM SHALL NOT have deployed the debug server. Live enablement SHALL be a separate step: the owner records an explicit enablement decision on #432, then the operator executes the runbook.
- THE SYSTEM SHALL NOT modify `docs/spikes/automation-control-plane.md`, the #300 proposal artifacts, `events/` schemas, streams or ACLs, mctl-api, Scout, Getmatch (`labs/mctl-getmatch`) or any existing consumer or watcher.

Protocol and dialects
- WHEN the debug server starts THE SYSTEM SHALL run exactly one Events profile, selected by `EVENTS_PROFILE`. `openai-webhook` is the primary profile. `sep3415` is optional and is used only after it negotiates a compatible revision. Each profile SHALL be pinned to a source URL, a retrieval date and a content SHA-256, all recorded in `docs/spikes/chatgpt-mcp-events-live/SOURCES.md`.
- IF a request carries a field, method or capability key that belongs to the other profile THEN THE SYSTEM SHALL reject it with a protocol error and log the rejection. It SHALL NOT silently accept or translate the field.
- WHILE any profile is active THE SYSTEM SHALL offer webhook delivery only. Poll and SSE Events delivery SHALL be neither advertised nor served.
- WHEN a client initializes and discovers the server THE SYSTEM SHALL advertise exactly one event type, `test.ping`, and no tools that mutate state. At most one read-only tool, `debug_status`, may be advertised, and it returns redacted server state.
- THE SYSTEM SHALL record the following stages as separate protocol-metadata log stages, so that discovery at plugin registration is distinguishable from subscription in a conversation:
  - initialize;
  - server/discover;
  - `events/list`;
  - subscribe;
  - callback verification;
  - each delivery attempt;
  - unsubscribe.

Event content
- WHEN the owner emits an event THE SYSTEM SHALL send a `test.ping` payload containing only `eventId` (random), `nonce` (128-bit random), `emittedAt` (RFC 3339) and `profile`. It SHALL contain no vacancy, digest, secret or user content.

Authentication and authorization
- WHILE the server runs THE SYSTEM SHALL require an OAuth 2.1 bearer token on the MCP endpoint. Tokens SHALL come from the embedded single-owner authorization server: PKCE S256, an owner passphrase at `/authorize`, and a redirect URI matched against `OAUTH_REDIRECT_ALLOWLIST`. Anonymous subscription SHALL be impossible.
- WHILE the server runs THE SYSTEM SHALL expose the emit control only on `/owner/*`, authenticated by a separate `OWNER_EMIT_TOKEN`. `/owner/*` SHALL NOT appear in MCP discovery or OAuth metadata, and an MCP OAuth token SHALL be refused there.

Callback and delivery security
- WHEN a subscribe request names a callback URL THE SYSTEM SHALL accept it only if all of these hold, and SHALL refuse it otherwise:
  - the scheme is `https`;
  - the port is 443;
  - the host is in `CALLBACK_HOST_ALLOWLIST`;
  - every resolved address is public unicast;
  - the delivery connection dials the pinned resolved IP with TLS verification for the allowlisted name (DNS-rebinding protection).
- IF `CALLBACK_HOST_ALLOWLIST` is empty THEN THE SYSTEM SHALL refuse every subscription (fail closed).
- WHEN the server delivers or verifies a callback THE SYSTEM SHALL follow no redirects. It SHALL use a 5 s connect timeout and a 10 s total timeout, and read at most 4 KiB of the response body.
- WHEN a subscription is created THE SYSTEM SHALL use the client-supplied secret for signing. It SHALL perform the profile's challenge verification before the subscription becomes active. Each delivery SHALL be signed as the profile requires.
- IF secure callback verification or the auth flow cannot be completed with a given client THEN THE SYSTEM SHALL keep the subscription inactive, and the runbook SHALL classify that leg as `BLOCKED_ACCOUNT_OR_SECURITY`.
- WHILE a subscription exists THE SYSTEM SHALL enforce these limits:
  - TTL of at most 24 h, and never beyond the server's `EXPIRES_AT`;
  - at most 4 active subscriptions;
  - at most 10 emits per subscription;
  - at most 3 retries, with backoff 1 s, 4 s and 16 s, and only on timeout or a 5xx response;
  - one `eventId` per logical emit, reused across retries;
  - deduplication of owner emits by `Idempotency-Key`.

Lifetime, revocation and logging
- WHEN unsubscribe or owner revocation completes THE SYSTEM SHALL start no new delivery attempt for that subscription. An attempt already in flight may finish, and its outcome SHALL be logged as `in_flight_at_revoke`.
- WHEN the clock passes `EXPIRES_AT` (at most 24 h after start) THE SYSTEM SHALL answer every request except `/healthz` with 410 and SHALL drop all in-memory state.
- WHILE the server runs THE SYSTEM SHALL keep all state in memory only. It SHALL NOT log any of the following:
  - secrets, tokens or full callback URLs (only the scheme and host are logged);
  - raw conversation identifiers;
  - full nonces.
  Subscription handles and nonces SHALL be logged as `HMAC-SHA256(LOG_KEY, value)[:12]`.

Live test and verdict
- WHEN the live test runs THE SYSTEM (via the runbook) SHALL use two legs:
  - leg A: an ordinary Chat conversation, not Work and not a dot;
  - leg B: a Work conversation.
  Each leg SHALL have a distinct subscription and nonce. The runbook SHALL record the following for each leg:
  - date;
  - client surface;
  - build, if observable;
  - plan;
  - plugin connection and approval settings;
  - the conversation ID before and after, kept privately with only a hash in the repo;
  - the last stage reached.
- WHEN delivery evidence is evaluated THE SYSTEM SHALL count a leg as a pass only when all of these are observed:
  - a new assistant turn containing the nonce;
  - the same conversation ID before and after;
  - no user message or gesture at arrival;
  - no polling, timer or Scheduled slot.
  A 2xx response alone, a notification, a new task chat, a Work chat used for leg A, a dot, or an API-only conversation SHALL NOT count as a standard-Chat pass.
- IF the Work control leg fails THEN THE SYSTEM SHALL classify standard Chat as `INCONCLUSIVE_CONTROL_FAILED`, never as `NOT_OBSERVED_STANDARD_CHAT`, unless a security or account block applies.
- WHEN the verdict is published THE SYSTEM SHALL give one standard-Chat verdict and a separate Work verdict, computed by the tested `verdict.Classify` rule. It SHALL scope both to the observed account, plan and date, and SHALL make no universal claim.
- WHEN the live test ends THE SYSTEM SHALL have:
  - unsubscribed every subscription;
  - called `/owner/teardown`;
  - retired the service;
  - deleted its Vault secrets;
  - recorded the teardown in the report.

## Out of scope

- Any Scout, Getmatch, mctl-api, event bus (`events/`, Valkey streams and ACLs), watcher or consumer change. Digest persistence. Real vacancy, digest or customer data.
- New shared production infrastructure, custom domains, a database, or persistent volumes.
- Browser automation, private ChatGPT APIs, credential or cookie extraction, and evasion of client controls.
- Buying a new ChatGPT plan, or spending beyond the approved budget (no model spend; one small labs pod for at most 24 h).
- Changing or re-deciding #300. Implementing the #377 or #407 production MCP Events adapter.
- Any later integration into Scout, Getmatch or MCTL production. That needs a separate owner decision.

## Open questions

- Hosting identity: the recommended host is the auto domain `labs-mcp-events-debug.mctl.ai`, built from `mctlhq/.github` with `dockerfile_path`. Whether `mctlhq/.github` is buildable and bindable for the `labs` tenant was not observed: `mctl_get_repo_binding` was refused in this run. The fallback is a one-commit mirror into a new private repo, `mctlhq/mcp-events-debug`.
- Callback hosts: the OpenAI hosts that send subscribe requests and receive callbacks were not observed in this run. The implementer pins them from the docs into `SOURCES.md`. If the docs do not name them, the owner supplies `CALLBACK_HOST_ALLOWLIST` at enablement, and an empty list fails closed.
- OAuth redirect URI: whether ChatGPT plugin connections still use `https://chatgpt.com/connector/oauth/*` is unconfirmed. That pattern is in mctl-api's `OAUTH_ALLOWED_REDIRECT_URIS`, as read by the earlier #432 proposal, and is not re-read here.
- Whether a ChatGPT plugin accepts this auth shape at all (DCR plus PKCE against an embedded authorization server) is unknown until the owner connects it. If it does not, the leg is `BLOCKED_ACCOUNT_OR_SECURITY`.
- The Work verdict vocabulary is not defined by the issue. This proposal uses `PASS_WORK_NATIVE_PUSH | NOT_OBSERVED_WORK | BLOCKED_ACCOUNT_OR_SECURITY`.
- The owner's current plan and rollout state (#300 recorded Plus), and whether Work or MCP Events is enabled on that account, are unknown until observed.
- Whether the closed or reopened browser leg and the optional Android Voice check are feasible depends on the client surfaces available to the owner. Both are optional and run after the core result.
