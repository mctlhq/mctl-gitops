# Design: issue-457-epic-workitem-ai-conversation-session-bi

## Current state

Evidence pins for this run. All were read on 2026-12-02. Tags follow the
`journey-intent-correlation.md` convention: `[CODE]`, `[CONFIG]`, `[LIVE]`,
`[DOC]`, and `unknown (not observed)`.

| Repository | Pin | Used for |
| --- | --- | --- |
| mctlhq/.github | `090b8ffc75b58db778cbfb38dbca5195e894ac31` | `events/README.md`, `roadmap/spikes/*.yaml`, `roadmap/epics/claude-remote-inbound-channels.yaml`, `docs/spikes/journey-intent-correlation.md`, `AGENTS.md` |
| mctlhq/mctl-api | `6655fe204903aa05ebf74a99b83889161240c3c5` | `internal/workitems/{types,store,inputs,delegation_grants,apply_schema}.go`, `internal/api/handlers_work_items.go`, `internal/events/`, `docs/work-context-contract.md` |
| mctlhq/mctl-claude-remote | `34369cf9873745a3b4d5c63ac851d976b81f428d` | `plugin/mctl-bridge/README.md`, `plugin/mctl-bridge/hooks/state.py`, `src/appserver.ts`, `docs/chatgpt-orchestrator-bridge.md` |
| mctlhq/mctl-gitops (checkout) | `$MCTL_GITOPS_ROOT` as mounted | `services/labs/claude-remote/values.yaml` |

### mctlhq/.github (this repository)

This repository holds contracts and roadmap, not runtime code. Relevant pieces:

- `events/README.md` and `events/schemas/event-envelope.v1.schema.json`
  define `mctl.events/v1`. The envelope is closed, at most 4096 bytes, and
  carries references only. `type` is `<domain>.<entity>.<action>`, and
  `subject` is a `kind` plus up to 11 string refs of at most 256 characters.
  Streams are `mctl:events:{telegram,github,synthetic,audit}`, with "one
  consumer group per session". Delivery is at-least-once with dedupe by `id`.
  `[CODE]`
- `roadmap/epics/claude-remote-inbound-channels.yaml` (lifecycle `completed`)
  already proved that a Valkey event can wake a running Claude Code session
  through a Channel. `[CODE]`
- `roadmap/spikes/conversation-sessions.yaml` (decided
  `REUSE_CURRENT_RUNTIME_WITH_SESSION_ROUTER`) and `duet-sessions.yaml`
  (decided) cover Telegram conversation sessions and proactive sessions. They
  do not cover binding external AI-client sessions to a WorkItem. `[CODE]`
- `docs/spikes/journey-intent-correlation.md` (proposed `REUSE_WORK_ITEM_ID`)
  establishes `wi_` as the journey key and the rule that "only mctl-api
  asserts `wi_`". `[DOC]`
- The spike-report convention used here: `docs/spikes/<name>.md`, an optional
  stdlib reference model in `docs/spikes/<name>/`, a
  `roadmap/spikes/<name>.yaml` SpikeDefinition at `lifecycle: proposed` with
  no `decision` block, and an `AGENTS.md` "Spikes" entry.

### mctl-api `SurfaceRef` (what exists, verified at the pin)

- `internal/workitems/types.go` defines
  `SurfaceRef{WorkItemID, Surface, ExternalID, ActorExternalID, FirstSeenAt, LastSeenAt}`.
  `surfacePattern` is `^[a-z][a-z0-9_-]{0,31}$` ("a label, never an
  identity"), and `MaxExternalIDBytes = 256`. `[CODE]`
- `internal/workitems/store.go` contains the DDL `work_item_surface_refs`, with
  PK `(work_item_id, surface, external_id)` and `ON DELETE CASCADE`.
  `LinkSurface` upserts under `pg_advisory_xact_lock("workitem:"+id)` and
  refreshes `last_seen_at`. On insert it appends `surface_linked` with no
  external ids. `[CODE]`
- `internal/workitems/inputs.go`: `SurfaceRefInput.validate` checks length
  and runs `scanSecrets` on `external_id`. There is no host-specific
  normalization and no URL refusal. `[CODE]`
- `internal/api/handlers_work_items.go` `LinkWorkItemSurface` serves `POST
  /api/v1/work-items/{id}/surface-refs`. It requires a visible item and the
  write role. A relay is pinned to its own surface by `mutationFor`.
  `delegatedActorIsSubject` refuses an `actor_external_id` that is not the
  delegated subject's own live surface identity. An `Idempotency-Key` is
  refused because the route is idempotent by tuple. `[CODE]`
- **No read, resolve or unbind path exists.** The only SELECT on the table is
  `Store.SurfaceRefBound` (`internal/workitems/delegation_grants.go`). That
  read is security-relevant: a row whose `(surface, actor_external_id)`
  matches a `SurfaceIdentityLink` scopes a `sil_` delegation grant to the
  item (`internal/delegation/store_resolver.go` `resolveSurfaceLink`).
  `[CODE]`
- `internal/workitems/apply_schema.go` grants the work-items role only
  `SELECT, INSERT, UPDATE` on `work_item_surface_refs`, with no DELETE. No
  code reads `WORKITEM_SURFACE_RETENTION_DAYS`. The contract lists it under
  "Configuration (planned)", so the surface-ref retention sweep is
  **documented but not implemented** at the pin. `[CODE]`
- No MCP tool registers or reads surface refs: `internal/mcp` does not
  reference them. `[CODE]`
- The contract `docs/work-context-contract.md` excludes "push/fan-out
  delivery, or any real-time subscription mechanism" from its scope. It says
  surface refs keep "only surface kind, the external IDs needed for reply
  routing, the linked principal, and first/last-seen timestamps". The linked
  principal is **not** stored in the current table. `[DOC]` vs `[CODE]` gap.
- `internal/events` publishes reference-only GitHub PR envelopes to
  `mctl:events:github` through a PostgreSQL outbox and relay. No WorkItem
  event type exists. `[CODE]`

### mctl-claude-remote (what exists)

- Claude Code: `plugin/mctl-bridge/hooks/state.py` (SessionStart /
  UserPromptSubmit / Stop) writes `session_id`, `source` and busy/idle to
  `~/.mctl-bridge/state/<claude pid>.json`. `docs/chatgpt-orchestrator-bridge.md`
  records that `CLAUDE_CODE_SESSION_ID` is set in the channel process and
  that `/clear` keeps the pid but issues a **new** `session_id`. The env var
  is therefore only the initial value, and the hook file is authoritative.
  `ops/slot.sh start <slot> <repo> --resume <id>` accepts a UUID only.
  `[CODE]` + observed-by-author `[DOC]`
- Codex: `src/appserver.ts` is a JSON-RPC client over the app-server Unix
  socket, using `thread/list`, `thread/resume`, `turn/start {threadId}` and
  notifications matched on `threadId` + `turnId`. The waker takes
  `wakelock:<thread_id>`. The doc states that "A process with that uid can
  start turns in any thread", so local socket access is all-or-nothing.
  `[CODE]`
- ChatGPT: the "orchestrator" in that design is a **Codex app-server thread
  driven from the ChatGPT desktop app's remote connection**, not an ordinary
  ChatGPT web Chat. No code observes or delivers to a ChatGPT web
  conversation id. `[CODE]`
- Valkey Channel adapter: the claude-remote README for `events/` describes
  one consumer group per session, `ack_event` and an XACK after the
  acknowledgement. `[DOC]`

### Deployed state checked:

- `mctl_get_service_config labs/claude-remote` returned image `0.31.0`, host
  `claude-remote.mctl.ai`, `base-service`, no database. `[LIVE]`
- `$MCTL_GITOPS_ROOT/services/labs/claude-remote/values.yaml` shows
  `replicaCount: 0`, "Paused 2026-10-29: the Claude account this pod signs in
  with is on hold". It also shows `MCTL_EVENTS_ENABLED: "true"`,
  `CLAUDE_REMOTE_MODEL: "claude-haiku-5-5"`, and session self-management that
  rotates the session id when the transcript exceeds
  `SESSION_ROTATE_MAX_MB` (20). The comments record mctl-claude-remote#66: a
  Haiku session faked an `ack_event` by writing to `/tmp`. `[CONFIG]`
- `mctl_get_service_status admins/mctl-api` returned "ArgoCD application not
  found: admins-mctl-api". The gitops `services/` tree has no mctl-api
  directory. **mctl-api's deployed config, `WORK_ITEMS_DISABLED` and live
  surface-ref rows are unknown (not observed).** This is not evidence that the
  store is off.
- mctl-api, mctl-claude-remote and mctl-agents `main` SHAs came from `gh api
  repos/mctlhq/<repo>/commits/main` (read-only).

### Client identifier matrix

| Host | Identifier | Who can legitimately observe | Rotation / expiry | Resumable | Supported delivery into the existing conversation | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| Claude Code CLI | `session_id` (UUID) | hooks and processes of the same local user (hook stdin, `CLAUDE_CODE_SESSION_ID` env) | new id on `/clear` with the same pid; claude-remote rotates past 20 MB | yes, `claude --resume <uuid>` | Claude Code Channels MCP server (mctl-events / mctl-bridge adapter) | `[CODE]` `[CONFIG]` |
| Claude.ai web / desktop chat | conversation UUID in the URL | anyone holding the URL; no first-party export to a third party | stable per conversation | user-only | none known | `[DOC]` unknown (not observed) |
| Codex app-server / Desktop | `threadId` | the local uid with socket access (all threads) | persistent in `~/.codex/sessions`; no expiry observed | yes, `thread/resume` | `turn/start {threadId}` over the local socket | `[CODE]` |
| ChatGPT web Chat | conversation id in `/c/<id>` | URL holder | stable | user-only | none supported. Native MCP Events push is #432 (unverified); browser automation is out of scope | `[DOC]` unknown (not observed) |
| OpenAI API (Responses / Conversations) | API conversation object id | API key holder | API retention | yes, by API | API call, not the ChatGPT UI | `[DOC]` not verified in this run; not the same object as a ChatGPT Chat |

Consequence: only Claude Code and Codex have an identifier that the
**binding principal's own local adapter** can observe and deliver to
through a supported mechanism. Claude.ai and ChatGPT web are
"notification-fallback only".

## Proposed solution

### Verdicts (proposed, owner decides)

API: **EXTEND_COMPATIBLY**. Reuse WorkItem and SurfaceRef as correlation; routing authority is a separate logical enrollment with immutable owner and device/session proof, preference, revision, expiry and revocation. Prefer existing storage only if it can preserve legacy writers and sil_ authorization without coupling their lifecycles; a related routing-enrollment/delivery table in the same PostgreSQL store is acceptable and not a second WorkItem database. No runtime changes in #457.

Browser: **DEFER_BROWSER** for delivery implementation, not abandonment of #194. Keep a separate feasibility research question (official supported interfaces and service terms; Playwright against a local mock only). Existing web Chat conversation ID may be stored as owner-consented correlation, never a routable target absent a supported and separately approved mechanism. Notification/deep-link with user action is fallback. No live account, browser send, scraping or bypass. Native Events #432 remains independent.

### Target sequence (future child scope)

1. Owner explicitly selects WorkItem and destination. Trusted local adapter observes exact host/account/device/session and epoch using supported interfaces. Server issues expiring single-use challenge scoped to tenant, principal, WorkItem and adapter key. Adapter signs/proves challenge using enrolled device identity and checks local session control; server validates both owner consent and proof. Enrollment is a separate security design gate, not an assertion that hooks alone prove ownership. If absent, stay non-routable.
2. Canonical WorkItem mutation and outbox record commit atomically; relay publishes stable reference-only event to Valkey. Producer ownership mctl-api #1234, mock consumer/adapter #194; actual producer and ACL activation split into separately approved work. Use string version and source event ref under mctl.events/v1; verify schema and consumer parser, no session identifiers in envelope.
3. Router resolves canonical event and current WorkItem/authority, under a transaction and unique delivery key (tenant, wi_id, event_id). Persist exact selected binding_id, revision, session epoch and origin evidence; only one explicit owner-designated preferred target. Heartbeats cannot change preference; retries never reselect. Unknown origin, unsupported or ambiguous target, stale/future/malformed version, revoked/expired or missing authority -> refuse/suppress. No automatic wake for binding, heartbeat, ack or wake-caused mutations.
4. Reserve a one-use dispatch permit scoped to the persisted target, revision, epoch, event, expiry and attempt. Revalidate tenant, principal, current binding revision, consent, live adapter and version at admission, atomically with claim state; adapter serializes local clear/rotation and handoff, checks exact target and epoch again immediately before handoff. Revoke and admission share a fence: revoke before admission refuses; already admitted/in-flight may complete and is reported separately. If a host cannot enforce the exact target or boundary, no automatic dispatch. No false guarantee of retracting an accepted external turn.
5. Send a fixed reference-only notice, never an approval or authorization. Ledger states claimed, dispatching, acknowledged, refused, unknown; atomically record receipt when supported. Crash after permit consumption or external call before durable ack is ambiguous: mark unknown, reconcile using supported exact receipt or operator decision, never blindly retry/reselect. XACK is transport acknowledgment, not proof of host execution. Persist dedup/tombstone over configured replay horizon; after horizon reject old events. Reconcile pending entries on restart. Exactly-once host turn is not promised.
6. All subsequent actions use canonical MCTL identity and existing grants/MFA; no session identifier, adapter proof or notification widens privilege. Raw transcripts and credentials remain local.

### Minimal contract and data model (for #1234, not executable DDL)

- Keep existing work_item_surface_refs tuple, actor_external_id and legacy LinkSurface behavior for correlation; never let legacy upsert update routing enrollment, ownership, consent or heartbeat. Restrict new host normalization to new routing enrollment so legacy URL-shaped references do not regress.
- Routing enrollment needs opaque binding_id, wi_id, tenant, immutable canonical owner principal, host, provider account/device enrollment ref, opaque normalized session ID, epoch, binding revision, consent revision, preferred flag, verified_at, heartbeat_at, expires_at, revoked_at/by. Choose a related table if existing PK cannot safely distinguish device/account/owner or keep legacy behavior. Unverified refs and web fallback remain non-routable. Ownership conflicts refuse; refresh requires same enrolled adapter and expected revision/epoch. Explicit re-enrollment after revocation creates a new revision/identity, never silently revives a tombstone.
- Define dedicated authenticated bind/confirm/list/revoke/prefer/heartbeat operations with no raw external IDs in URLs/query strings; adapter delivery operations accept opaque binding/event references. Principal from canonical authenticated identity, not request body; live membership and visibility on each call. List minimal metadata; raw IDs only for owner or explicitly authorized human admin, no global digest oracle. API schema, rate limits, audit and retention plan are child deliverables.
- Preserve sil_ authorization separately from routing consent: routing revoke/expiry is not a delegation revoke. If future change couples them, require separate decision, all-reader revocation fences and rollback-safe migration before activation. Old code ignoring revoked_at must not be reintroduced after delegation revocations. Existing delegatedActorIsSubject checks remain untouched.
- Durable routing claim can be a small related PostgreSQL record keyed by tenant/wi/event, with binding revision/epoch, attempt state, permit expiry and receipt reference. Define transactional selection/admission, lease and uncertain outcome semantics; keep events for bounded replay horizon, retain tombstones until old events cannot be admitted. No new database, scheduler or executor.
- Explicit expiry independent of cleanup: stale/expired rows cannot route. Define deletion, purge/minimal tombstone, rotation, adapter revoke and preference reset, and test against legacy clients.

### Threat model and failure cases

| Threat | Required mitigation |
| --- | --- |
| Stolen or guessed session ID; same tuple registered by different principal | Trusted enrolled adapter challenge + owner consent; immutable owner, conflict denial, no caller-supplied identity |
| Two consumers, changing last_seen/preference, replay | Transactional immutable target per event, unique durable claim, heartbeat never changes preference |
| Revoke or /clear between resolve and send | Revision/epoch fence at admission and local gate; in-flight semantics; refuse unsupported hosts |
| Crash after external handoff | Unknown, reconcile, no blind retry or reroute |
| Missing origin or feedback loop | Authenticated server-side origin reference, suppress unknown/self/causal wake, bounded eligible event classes |
| Legacy rollback resurrects sil_ grant | Separate routing and delegation; separately gated monotonic migration if coupled |
| Cross-tenant reference leak | Tenant/owner membership and adapter scope on each operation, reference-only envelopes, no raw IDs in logs or URLs |
| Expired binding or long replay | Explicit expiry, retained dedup/tombstone, bounded event age, deny old replay |

### Cost and operations

No live measurement. Evaluate indexed claim transactions, bounded retention, relay lag, consumer-group growth, ACL scope and recovery in fixtures; measure before live pilot. Do not expose all tenants' work-item event references to every adapter: prefer server-side authorized routing or scoped delivery; prove isolation before selecting stream topology. Existing Valkey/outbox are reuse candidates, not permission to expose a new shared stream.

## Alternatives

1. New independent chat store/service or runtime: rejected. A related routing enrollment/claim table within the existing WorkItem database is acceptable if required for security.
2. Broadcast IDs or event content to all sessions: rejected. Reference-only envelopes and authorized server-side selection.
3. Browser automation: deferred for live implementation; retain #194 feasibility, local mocks and supported notification fallback, without changing #432.
4. Unmodified SurfaceRef and latest heartbeat winner: rejected; ownership, consent, revocation, selection and delivery claims must be explicit.

## Platform impact

#457 is documentation/reference model only; no runtime, schema, permissions, merge/deploy or roadmap activation. Future #1234 owns binding contract and transactional outbox design; #194 owns mock routing/adapter and browser feasibility. Real producer/stream/ACL and activation require explicit separate reviewed GO. Use a routing-only kill switch and fail closed on rollback; preserve durable claims/revocations across rollback. Do not roll back to a delegation reader ignoring revocation if that behavior is ever introduced. Deployed mctl-api configuration remains unobserved; labs/claude-remote is paused. Verify runtime and pin actual GitOps commit before any live proof; the original mounted checkout was not pinned. No claim of live E2E or measured cost.
