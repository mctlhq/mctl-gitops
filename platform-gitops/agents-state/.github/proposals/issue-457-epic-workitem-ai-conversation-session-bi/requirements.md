# WorkItem to AI conversation session bindings and event-driven continuation (research and contract proposal)

## Context

Issue mctlhq/.github#457 asks for a way to bind a canonical MCTL WorkItem
(`wi_...`) to the real session or conversation identifiers of Claude Code,
Codex (app-server / Desktop) and ordinary ChatGPT Chat. The goal is that an
authorized MCTL event can later reach the right existing client conversation,
while no AI conversation becomes the source of execution truth. The owner GO of
2026-12-02 authorizes one investigator-only DevLoop on this coordinating issue:
a research report and requirements/design/tasks, stopping at `proposed`. It
does not authorize an implementer, live browser sends, external account access,
production event delivery, new permissions, deploys, merges, approval
automation or activation of a roadmap manifest. Child DevLoops
(mctlhq/mctl-api#1234, mctlhq/mctl-claude-remote#194) need separate approval.

The building blocks mostly exist already. mctl-api has `SurfaceRef` and
`work_item_surface_refs`, plus `POST /api/v1/work-items/{id}/surface-refs` with
an upsert on `(work_item_id, surface, external_id)`. Platform events use
Valkey Streams with `mctl.events/v1` envelopes. mctl-claude-remote has
Claude Code session-id hooks, a Claude Code Channels adapter and a Codex
app-server client. What is missing is a contract: which identifiers exist per
host, who may register them, how a binding is listed, resolved, revoked and
aged out, and how one event selects exactly one target without becoming an
authorization path. The research verdicts are proposed separately for the API
and for the browser. API: **EXTEND_COMPATIBLY**, which keeps the existing
table and extends the existing WorkItem correlation contract with a separately fenced routing enrollment and durable delivery claims in the existing database; physical schema is decided by the child design.
Browser: **DEFER_BROWSER**.

## User stories

- AS a WorkItem owner I WANT to explicitly bind my running Claude Code session
  or Codex thread to one WorkItem SO THAT a later state change of that WorkItem
  can wake that same session instead of my polling for it.
- AS a WorkItem owner I WANT to list and revoke my bindings SO THAT a stale,
  renamed or compromised session stops receiving events.
- AS a client adapter (mctl-claude-remote events adapter) I WANT to ask
  mctl-api whether my own bound session is the selected target for an event
  SO THAT exactly one conversation is woken and no other adapter duplicates it.
- AS a platform operator I WANT the session reference treated as untrusted
  correlation metadata SO THAT possession of a session id or chat URL never
  grants authority to create, approve, execute, merge or deploy anything.
- AS the roadmap owner I WANT a host-by-host identifier matrix that tags each
  claim as documented, synthetic or observed SO THAT nobody builds on an
  unverified claim such as native ChatGPT Chat push or reliable web
  automation.

## Acceptance criteria (EARS)

Research deliverables (this repository):

- WHEN the research report is published THE SYSTEM SHALL record pinned 40-hex
  commits for every repository read (at least mctlhq/.github, mctl-api,
  mctl-claude-remote, mctl-gitops) and tag each claim `[CODE]`, `[CONFIG]`,
  `[LIVE]`, `[DOC]` or `unknown (not observed)`.
- WHEN the report describes a host identifier THE SYSTEM SHALL state for that
  host (Claude Code CLI, Claude.ai web/desktop, Codex app-server/Desktop,
  ChatGPT web Chat, OpenAI API) the identifier name, its format, who can
  legitimately observe it, when it rotates or expires, whether it is
  resumable, and the supported delivery mechanism, or `none`.
- THE SYSTEM SHALL publish two separate verdicts, one for the API
  (`REUSE_SURFACEREF | EXTEND_COMPATIBLY`) and one for the browser
  (`DEFER_BROWSER` or a documented alternative), and SHALL leave the spike
  manifest at `lifecycle: proposed` with no `decision` block.

API contract (future #1234, separate GO; revision 2):

- Existing SurfaceRef is correlation metadata, never proof of session control or authorization. Legacy writers remain non-routable; existing sil_ semantics must not be widened. Separate correlation from routing enrollment logically, and use a related table if the existing tuple cannot safely express principal/device ownership and lifecycle. No new database or service.
- Only an explicitly consenting authenticated principal plus a trusted, enrolled local adapter may activate a routable binding. The adapter proves control of the exact host/account/device/session/epoch through a supported local interface and a short-lived, single-use server challenge bound to these values and the WorkItem. A caller-supplied ID, OAuth token alone, URL, or model assertion cannot prove control. If no trustworthy proof exists, keep notification-only.
- Use canonical principal IDs, tenant, host/account/device and normalized opaque session ID. Binding identity/owner is immutable; same-owner retry is idempotent. Other-principal conflicts fail closed without existence leakage. Legacy LinkSurface upsert cannot refresh or change routing ownership, consent, expiry or epoch. Transfer/rebind requires fresh proof and explicit consent; no implicit resurrection of revoked rows.
- Only one explicitly preferred active destination per WorkItem and consenting principal; initial MVP selects one owner-designated recipient per WorkItem, no fan-out. Heartbeat updates liveness only, never preference. No implicit fallback on stale, absent or ambiguous target.
- Bindings have monotonic revision, session epoch, explicit expires_at, revocation and bounded heartbeat freshness; rotate/clear invalidates old epoch immediately. Verify current tenant membership, work-item visibility, principal, adapter enrollment, consent and binding revision on each use. List returns raw IDs only to the binding owner or authorized human admin; others receive minimal redacted metadata, not correlatable hashes. No IDs in query strings or logs.
- Routing revocation does not grant or silently restore sil_ delegation authority. Keep existing delegation behavior separate unless a separately reviewed migration proves a monotonic revocation fence on every reader, including rollback. If extending shared SurfaceRefBound, prohibit rollback to a reader ignoring revocation while revoked rows exist. Default to routing-only revocation with explicit separate delegation revocation.
- Define retention, deletion/tombstone, expiry and renewal before any real pilot. Proposed TTL values are configuration candidates only; expire even without a sweeper. Missing/unreadable authority returns explicit unknown and refuses delivery.

Event routing (future #194 and producer work in #1234, separate GO):

- mctl-api owns transactional WorkItem mutation + reference-only outbox insertion (same transaction/database); stable source event identity, typed version, and relay/ACL/retention contracts. Validate the existing closed envelope, including string state_version; carry no session IDs, URLs or intent text. Mock producer first; real producer requires separate reviewed authorization and GitOps stream/ACL change.
- Session router atomically persists one target and binding revision/epoch per (tenant, WorkItem, event_id) with a unique durable claim; selection cannot change on redelivery, heartbeat, preference change or worker restart. No consumer-group-only dedup. Never send on failed/unknown read, stale binding, mismatched event or revoked authority.
- Model claimed -> dispatching -> acknowledged / refused / unknown. Revalidate at dispatch admission; bind a one-use permit to event, target, revision, epoch and expiry. Adapter checks actual local session and epoch immediately before handoff under a local serialized gate. Define revocation/dispatch linearization: revoke before admission refuses; after admission may be in flight, never claim retroactive cancellation. If host cannot enforce exact target/fence, do not deliver. Crash after external handoff or ambiguous response -> unknown, reconcile via supported receipt if available, no blind retry or reroute. Do not promise exactly-once external execution.
- Current source event provenance lacks authenticated conversation identity. Resolve server-owned origin binding from verified adapter request or a trusted event reference, not from event text or client claims. Unknown origin suppresses automatic wake in MVP. Suppress self-origin, restrict eligible state-transition event types, dedupe and bound causal hops; no events on binding/heartbeat/ack or agent-generated wake chains. Stale versions are dropped (notification-only outside the automatic wake path); future/malformed/unknown versions refuse.
- A wake is a fixed validated reference-only informational template, never approval, execution grant or instructions to take consequential actions. Retain all existing gates. Durable router receipt is distinct from Valkey XACK and a host/model ack; XACK only according to terminal/unknown reconciliation policy. No transcript collection, private content or external IDs in event/audit/log payloads.

Browser (not authorized by this GO):

- WHILE no separate owner GO, written service-terms review and owner opt-in
  exist THE SYSTEM SHALL NOT drive any browser, scrape credentials, call
  private web endpoints or read chat transcripts. The browser verdict SHALL
  stay `DEFER_BROWSER`, with notification fallback.

## Out of scope

- Implementing any mctl-api, mctl-claude-remote, mctl-events or gitops change.
  This proposal produces a report, a proposed spike manifest and a reference
  model in mctlhq/.github only.
- Live browser sends, external account access, connector enrollment,
  production event delivery, new Valkey ACL users or streams, deploys,
  merges, approvals or GO automation.
- Activating any roadmap epic manifest. The new spike manifest stays
  `proposed`.
- Native MCP Events and ChatGPT standard-Chat push (#377, #407, #432). These
  stay independent, and #432's no-browser-automation boundary is unchanged.
- MCP Tasks (#405), and any new scheduler, workflow engine, chat store or
  database.
- Storing transcripts, prompts or model conversation history.

## Open questions

- mctl-api's deployed state could not be observed. The
  `mctl_get_service_status admins/mctl-api` lookup found no Argo application
  named `admins-mctl-api`, and the inspected gitops `services/` tree has no
  mctl-api entry. Whether `WORK_ITEMS_DISABLED` is set in production, and the
  live row count of `work_item_surface_refs`, are unknown (not observed).
- `WORKITEM_SURFACE_RETENTION_DAYS` is documented in
  `docs/work-context-contract.md` under "Configuration (planned)". No code
  reads it at mctl-api `6655fe2`, and the work-items role has no DELETE grant
  on `work_item_surface_refs`. Routing must have explicit expiry independent of sweeping; retention/tombstone cleanup and deletion grants need a reviewed plan before a real pilot.
- Which principal should run the resolve call: the end user's own session
  (OAuth through MCP) or a per-surface service principal relaying with
  `X-MCTL-Surface-Actor` (a new `surface:claude_code` / `surface:codex`)?
  New surface principals are new permissions and need a separate GO. The first slice assumes user authentication plus independently enrolled adapter proof; service delegation and new permissions remain separate decisions.
- Freshness window per host (proposed default: 24h for Claude Code, 7d for
  Codex threads). This needs an owner value.
- Does Claude.ai (web/desktop) or ChatGPT web need any binding at all before a
  supported delivery path exists? The proposal allows binding for
  notification fallback only, never as a delivery target.
- `labs/claude-remote` is at `replicaCount: 0` (paused 2026-10-29 pending a
  Claude account review). Any live end-to-end proof in #194 depends on that
  being resolved, or on a local Mac mini bridge slot.
