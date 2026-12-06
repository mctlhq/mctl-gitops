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

- **API: `EXTEND_COMPATIBLY`.** Keep `work_item_surface_refs` and
  `SurfaceRef` as the only binding store. The current shape lacks five things
  that routing needs: a binding principal, revocation, routable consent,
  host-specific normalization, and any read or resolve path. Each can be
  added as a nullable or defaulted column or a new route without changing
  current writers. A plain `REUSE_SURFACEREF` would force either routing to
  every row or overloading `actor_external_id`. That column already carries
  `sil_` delegation semantics, so it must not be reused for routing.
- **Browser: `DEFER_BROWSER`.** No supported, terms-cleared mechanism to
  inject a turn into an existing ChatGPT or Claude.ai web conversation was
  found. The fallback is an informational notification through an existing
  surface such as Telegram. #432 stays the only path to native ChatGPT push,
  and its scope is unchanged.

### Sequence (target design, implemented only in the child issues)

```
1. bind   : user's Claude Code / Codex adapter (local, same uid)
            --(user's own OAuth)--> POST /work-items/{wi}/surface-refs
            {surface:"claude_code", external_id:<uuid>, routable:true}
            mctl-api records bound_by_principal from auth.
2. event  : mctl-api WorkItem transition commits -> outbox row -> relay ->
            XADD mctl:events:workitem  envelope{type:"workitem.item.changed",
            subject:{kind:"mctl.work_item", work_item_id, state_version,
            event_ref}}   (no session ids, no text)
3. resolve: each adapter holding a bound session reads the stream (one
            consumer group per session), then
            GET /work-items/{wi}/surface-refs/target?surface=..&external_id=..
            &event_id=..  -> {target:true|false, state_version_current}
4. deliver: only target:true delivers one escaped informational notice
            "wi_... changed to <state> (v<n>); re-read with mctl_get_work_item".
            ack_event -> XACK. Duplicate id -> no second wake.
5. act    : any action the session then takes goes through the existing
            authenticated MCP tools and grants. The notice authorizes nothing.
```

### Minimal API and schema diff (for mctl-api#1234)

Additive, in the existing `ApplySchema` block of `internal/workitems/store.go`:

```sql
ALTER TABLE work_item_surface_refs
  ADD COLUMN IF NOT EXISTS bound_by_principal TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS routable           BOOLEAN NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS revoked_at         TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS revoked_by         TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS work_item_surface_refs_routable
  ON work_item_surface_refs (work_item_id)
  WHERE routable AND revoked_at IS NULL;
```

- `SurfaceRef` gains `BoundByPrincipal`, `Routable`, `RevokedAt` with
  `omitempty`, so `workitem/v1` stays additive. Existing rows read as
  non-routable and unrevoked, so current behaviour is unchanged.
- Host subtype is carried in the existing `surface` label, which fits
  `surfacePattern`: `claude_code`, `codex`, `claude_ai`, `chatgpt_web`. No
  new column is needed. `SurfaceRefInput.validate` gains a per-surface
  normalizer: UUID for `claude_code`, the app-server thread id format for
  `codex`, and opaque ids only for `claude_ai` / `chatgpt_web` with `://`
  refused. `chatgpt_web` and `claude_ai` may never set `routable: true`.
- `SurfaceRefBound` adds `AND revoked_at IS NULL`. This only narrows a
  delegation scope and never widens one, and it needs its own negative test.
- Routes. All join the existing work-items authorization and the write
  rate-limit group for mutations:
  - `POST /api/v1/work-items/{id}/surface-refs`: unchanged, plus an optional
    `routable` field. `bound_by_principal` comes from `mutationFor`'s
    principal.
  - `GET /api/v1/work-items/{id}/surface-refs`: list. The external id is in
    clear for the binding principal and human admins, and `external_id_sha256`
    for everyone else.
  - `POST /api/v1/work-items/{id}/surface-refs/revoke` with body `{surface,
    external_id}`: by the binding principal or a human admin. It is an UPDATE
    (no new DELETE grant) and appends `surface_unlinked`.
  - `GET /api/v1/work-items/{id}/surface-refs/target?surface=&external_id=`:
    answers `target` only if the caller is `bound_by_principal` of that row
    and it is the single selected binding. Selection: routable, unrevoked,
    `last_seen_at` within the per-surface freshness window, newest first,
    then `(surface, external_id)` ascending. The response carries
    `state_version` so the adapter can judge staleness.
- Audit: `work_item.surface_linked`, `work_item.surface_unlinked`; surface
  only, never external ids. This matches the existing `auditWorkItem` rule.

### Event routing (for mctl-claude-remote#194, mocks first)

- New stream `mctl:events:workitem` and type `workitem.item.changed`, produced
  by mctl-api's existing `internal/events` outbox and relay pattern. The
  stream ACL user is a gitops change under its own GO. The envelope schema
  itself needs no change. `events/README.md` gains a row and a hydration line
  (`mctl.work_item` -> `mctl_get_work_item`).
- The adapter decides delivery only through `.../target`. A 503, 404 or
  `target:false` means no delivery. Loop guard: no delivery when the
  originating mutation's surface and external id equal the target's. The
  adapter compares the envelope `state_version` with the current one, and a
  lower value gives an informational notice only.
- The notice is a fixed template with only `wi_` id, state and version
  substituted, each validated against its pattern. No free text from another
  client enters the session (prompt-injection guard).
- The #66 lesson applies: an acknowledgement counts only through the real
  `ack_event` tool path, never through model-written files. Tests assert on
  the XACK.

### Threat model (summary; full table goes in the report)

| Threat | Mitigation |
| --- | --- |
| Someone who learned a session id or URL binds it to receive events | Binding requires an authenticated principal with write role. Delivery requires `bound_by_principal == caller`. Possessing an id grants nothing |
| A binding row widens a `sil_` delegation | Routing never reads `actor_external_id`; a revoked row stops binding a `sil_` grant |
| Duplicate fan-out to several sessions | Single deterministic target; per-session consumer group; dedupe by envelope `id` |
| Stale or replayed event triggers action | The notice is informational only; `state_version` comparison; actions go through existing grants and MFA |
| Cross-client prompt injection | Fixed template; no free text from other surfaces |
| Session id rotation (`/clear`, 20 MB rotate) | The adapter re-binds from the hook state file; the old row ages out of the freshness window or is revoked |
| Local uid can drive any Codex thread | Documented operator boundary; delivery only to the thread named by the user's own binding |
| Leakage of ids or URLs in logs | External ids never in audit, events or logs; digest in listings for non-owners |

### Cost and operations (estimated, not measured)

No live measurement was authorized. Estimates: one indexed SELECT per event
per bound adapter, four columns per row, and one stream with
`MAXLEN ~ 10000`. Measuring is a task in #194 (mock and fixture runs only).

## Alternatives

1. **New `session_bindings` table or service.** Rejected. It duplicates
   `work_item_surface_refs`, splits retention and the `sil_` scoping logic,
   and contradicts the issue's "without defaulting to a new database".
2. **Put session ids in the event envelope and fan out to every adapter.**
   Rejected. It leaks external ids into Valkey and the audit stream, against
   the `events/README.md` "references only" rule. It also makes every adapter
   a possible duplicate deliverer.
3. **Browser automation of ChatGPT / Claude.ai web as the delivery channel.**
   Deferred (`DEFER_BROWSER`). There is no supported control mechanism, it
   carries terms-of-service and anti-bot risk, and it needs credential
   proximity. #432's native-Events study is the supported path.
4. **`REUSE_SURFACEREF` with no schema change.** Rejected. There is no
   revocation, no consent flag and no binding principal, and overloading
   `actor_external_id` would collide with delegation semantics.

## Platform impact

- This proposal: documentation, a proposed spike manifest and a stdlib
  reference model in mctlhq/.github. There is no runtime, migration, resource
  or permission change, and no epic manifest is activated.
- The future mctl-api slice has additive `ADD COLUMN IF NOT EXISTS` only and
  is backward compatible: existing writers and readers are unaffected and
  existing rows are non-routable. Risk: the `SurfaceRefBound` narrowing could
  break a live `sil_` grant bound by a row someone later revokes. That is
  the intended behaviour, but it is covered by a test and the release note.
- The future routing slice adds a new stream and ACL user, which is gitops
  and a separate GO. `labs/claude-remote` is currently scaled to 0, so live
  proof depends on the account question.
- Retention: routable bindings would be swept only once the planned
  `WORKITEM_SURFACE_RETENTION_DAYS` sweeper exists. Until then the freshness
  window bounds selection, and revocation bounds use.
