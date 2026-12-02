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
table and adds nullable or defaulted columns and routes, with no new database.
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

API contract (specified here, implemented only under mctlhq/mctl-api#1234 after its own GO):

- WHEN a human principal acting directly, or a surface relay with a verified
  `SurfaceIdentityLink`, binds a session to a WorkItem THE SYSTEM SHALL record
  the binding principal (`bound_by_principal`) from authentication, never from
  the request body.
- WHEN a binding is created THE SYSTEM SHALL mark it routable only if the
  request sets `routable: true`. Existing rows and rows written by older
  clients SHALL stay non-routable.
- IF `external_id` contains a URL scheme (`://`), whitespace, or a value that
  fails the host's normalization rule (for example a non-UUID Claude Code
  session id) THEN THE SYSTEM SHALL refuse the binding with 400 and store
  nothing.
- WHEN the binding principal or a human admin revokes a binding THE SYSTEM
  SHALL set `revoked_at` and `revoked_by`, append a `surface_unlinked` event
  without external ids, and stop selecting that binding immediately.
- WHILE a binding is revoked THE SYSTEM SHALL exclude it from
  `SurfaceRefBound`, so a revoked row no longer scopes a `sil_` delegation
  grant.
- WHEN a caller lists a WorkItem's bindings THE SYSTEM SHALL return
  `external_id` in clear only to the binding principal or a human admin. Other
  tenant members SHALL receive the surface, timestamps and a SHA-256 digest
  of the external id only.
- WHEN an adapter asks whether its session is the target for
  `(work_item_id, event_id, state_version)` THE SYSTEM SHALL answer `target`
  for at most one non-revoked, routable, fresh binding. The selection SHALL be
  deterministic: the newest `last_seen_at` within the freshness window, then
  `surface` ascending, then `external_id` ascending.
- IF the item is outside the caller's tenant, private to another principal,
  or the caller's principal differs from the binding's `bound_by_principal`
  THEN THE SYSTEM SHALL answer 404 `work_item_not_found` or `not_target`, and
  SHALL NOT reveal whether another binding exists.
- WHILE the work-items store is unavailable THE SYSTEM SHALL answer 503 and
  adapters SHALL treat that as "unknown, do not deliver", never as "target".

Event routing (specified here, implemented only under mctlhq/mctl-claude-remote#194 after its own GO):

- WHEN a WorkItem event is produced THE SYSTEM SHALL carry only references in
  a `mctl.events/v1` envelope (`work_item_id`, `state_version`, `event_ref`),
  never session ids, chat URLs, intent text or any other content.
- WHEN an adapter receives an event whose `state_version` is lower than the
  WorkItem's current `state_version` THE SYSTEM SHALL deliver at most an
  informational, escaped notification and SHALL NOT trigger any create,
  approve, execute, merge or deploy action.
- WHEN the same event id is delivered more than once THE SYSTEM SHALL wake the
  target session at most once (dedupe by envelope `id` per consumer group).
- IF the event's originating mutation was made by the same surface and
  external id as the selected target THEN THE SYSTEM SHALL suppress delivery
  to that target to avoid self-loops.
- THE SYSTEM SHALL NOT log full conversation URLs, tokens, prompts, assistant
  replies or transcript content at any stage. Audit and events name the
  surface only.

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
  on `work_item_surface_refs`. Should the routable-binding slice wait for the
  retention sweeper, or carry its own expiry? The proposal assumes a per-row
  freshness window for selection, with deletion following the planned sweeper.
- Which principal should run the resolve call: the end user's own session
  (OAuth through MCP) or a per-surface service principal relaying with
  `X-MCTL-Surface-Actor` (a new `surface:claude_code` / `surface:codex`)?
  New surface principals are new permissions and need a separate GO. The
  proposal assumes the user's own authenticated session for the first slice.
- Freshness window per host (proposed default: 24h for Claude Code, 7d for
  Codex threads). This needs an owner value.
- Does Claude.ai (web/desktop) or ChatGPT web need any binding at all before a
  supported delivery path exists? The proposal allows binding for
  notification fallback only, never as a delivery target.
- `labs/claude-remote` is at `replicaCount: 0` (paused 2026-10-29 pending a
  Claude account review). Any live end-to-end proof in #194 depends on that
  being resolved, or on a local Mac mini bridge slot.
