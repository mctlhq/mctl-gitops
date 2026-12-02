# Tasks: issue-457-epic-workitem-ai-conversation-session-bi

Scope of this proposal: research artifacts in mctlhq/.github only. Tasks 1-6
are what an approved implementer may do here. Tasks 7-8 are hand-off
specifications for the child issues. They run only under their own reviewed
DevLoop approval and are not authorized by this proposal.

- [ ] 1. Write `docs/spikes/workitem-session-bindings.md`, the research report
  for mctlhq/.github#457. It contains the evidence-pin table
  (.github `090b8ffc`, mctl-api `6655fe20`, mctl-claude-remote `34369cf9`,
  gitops checkout), the tags `[CODE]/[CONFIG]/[LIVE]/[DOC]/unknown (not
  observed)`, the current-state inventory (SurfaceRef and its write-only path,
  the `SurfaceRefBound` delegation read, the missing retention sweeper, the
  claude-remote hooks and Codex app-server client, `labs/claude-remote`
  scaled to 0), the client identifier matrix, the sequence and the threat
  model, the minimal API/schema diff, host/terms compatibility, estimated
  cost, dependencies, rollback, and two separate proposed verdicts: API
  `EXTEND_COMPATIBLY`, browser `DEFER_BROWSER`. It also contains a
  "Non-claims" section: no automatic session-id capture is proven by
  #281 / mctl-agents#909, no native ChatGPT Chat push is claimed, and there is
  no reliable web automation. — DoD: every claim is tagged; every unobserved
  item says unknown (not observed); no prompts, URLs, tokens or transcript
  content appear; both verdicts are marked proposed.
- [ ] 2. Add the reference model `docs/spikes/workitem-session-bindings/model.py`
  (stdlib only, run with `python3 -I`). It models bindings
  (`surface, external_id, bound_by, routable, revoked_at, last_seen_at`),
  host normalization, deterministic target selection, dedupe by event id,
  the stale `state_version` downgrade to informational, the loop guard, and
  revoked-row exclusion from a `sil_` binding check. (depends on 1) — DoD:
  the model functions mirror the design's selection rule exactly; no network
  or file I/O outside the directory.
- [ ] 3. Add `docs/spikes/workitem-session-bindings/test_model.py` and
  `fixtures.json`: one synthetic WorkItem (`wi_synthetic...`), one synthetic
  event, and the negative cases listed under Tests. (depends on 2) — DoD:
  `python3 -I -m unittest discover docs/spikes/workitem-session-bindings`
  passes; fixtures are clearly synthetic and contain no real ids.
- [ ] 4. Add `roadmap/spikes/workitem-session-bindings.yaml`, a
  SpikeDefinition with `lifecycle: proposed`, `github.issue: mctlhq/.github#457`,
  outcomes `REUSE_SURFACEREF`, `EXTEND_COMPATIBLY`, `DEFER_BROWSER`,
  `execution.devloop: true` and `evidence.report` pointing to task 1, and
  **no** `decision` block. Add the header comment "Proposed verdicts live in
  the report only". (depends on 1) — DoD: the roadmap schema validation and
  tests under `roadmap/tests` pass; no epic manifest lifecycle is changed.
- [ ] 5. Add an `AGENTS.md` "Spikes" entry linking the report:
  "proposed only; decision pending owner". (depends on 1) — DoD: one entry in
  the existing list style; nothing else in `AGENTS.md` changes.
- [ ] 6. Write the child hand-off sections in the report: an mctl-api#1234
  spec (task 7) and an mctl-claude-remote#194 spec (task 8), each with
  explicit GO preconditions. (depends on 1) — DoD: each child section lists
  its DoD, its negative tests, and "not authorized by #457".
- [ ] 7. (Child mctl-api#1234, separate GO) Implement the additive columns
  `bound_by_principal`, `routable`, `revoked_at`, `revoked_by`, per-surface
  normalization in `SurfaceRefInput.validate`, the list/revoke/target routes,
  `revoked_at IS NULL` in `SurfaceRefBound`, `surface_unlinked` event and
  audit, and openapi plus `docs/work-context-contract.md` updates. — DoD:
  `go test ./internal/workitems/... ./internal/api/...` passes, including
  the negative tests T6-T14 against a Postgres test store.
- [ ] 8. (Child mctl-claude-remote#194, separate GO, depends on 7) Build the mock
  `workitem.item.changed` producer fixture, the adapter target check, a
  fixed-template notice, dedupe, the loop guard and re-bind on `/clear`, all
  against a local Valkey and a mocked mctl-api. A browser feasibility note
  stays a document only. — DoD: the mock E2E tests T15-T20 pass; no live
  stream, ACL user or deployment is changed.

## Tests

Reference model (tasks 2-3, this repository):

- [ ] T1. Bind a synthetic Claude Code session (UUID), resolve it → exactly
  one target.
- [ ] T2. Two routable bindings on the same item → the newest `last_seen_at`
  wins. Equal timestamps → `(surface, external_id)` ascending. The result is
  the same over 1000 shuffled orderings.
- [ ] T3. The same event id delivered three times → one wake.
- [ ] T4. Event `state_version` lower than the current one → informational
  notice, no action flag.
- [ ] T5. Originating mutation from the target's own surface and external id
  → no delivery (loop guard).

API negative cases (task 7; specified in the report, run in mctl-api):

- [ ] T6. `external_id` containing `https://chatgpt.com/c/...` → 400, no row.
- [ ] T7. A non-UUID `claude_code` id → 400.
- [ ] T8. `chatgpt_web` or `claude_ai` with `routable: true` → 400.
- [ ] T9. Wrong tenant or a private item of another principal → 404
  `work_item_not_found` on list, revoke and target.
- [ ] T10. A tenant member who is not the binding principal calls target →
  `target:false`; their list shows only the digest.
- [ ] T11. Revoked binding → never a target, and `SurfaceRefBound` returns
  false for its `(surface, actor_external_id)`.
- [ ] T12. A binding older than the freshness window → not a target.
- [ ] T13. Store unavailable → 503. The adapter treats it as no delivery.
- [ ] T14. Audit and events for bind and revoke contain no external id
  (asserted on serialized rows).

Mock routing E2E (task 8; mctl-claude-remote, local only):

- [ ] T15. Register a trusted local session, emit a synthetic event, and
  observe one delivery plus an XACK through the real `ack_event` path.
- [ ] T16. Session rotated by `/clear` → the adapter re-binds from the hook
  state file; the old id is not delivered to.
- [ ] T17. Two adapters for the same user with concurrent targets → exactly
  one delivers.
- [ ] T18. Revoked link mid-stream → the next event is not delivered.
- [ ] T19. Adapter restart → unacknowledged events are redelivered with
  attempt > 1 and deduped.
- [ ] T20. An envelope carrying any free-text field → rejected by the schema
  and acknowledged so it does not loop.

## Rollback

- This proposal touches only mctlhq/.github docs, the reference model, a
  proposed spike manifest and one `AGENTS.md` line. Rollback is reverting
  that PR. No runtime, data or permission state exists to undo.
- Child mctl-api slice (future): the columns are additive and defaulted.
  Rollback is redeploying the previous image. The extra columns are ignored
  by old code, and `routable` defaults to false so nothing routes. The
  `WORK_ITEMS_DISABLED` kill switch remains the emergency stop for all
  work-item routes.
- Child routing slice (future): set the adapter's WorkItem stream
  subscription off (keep `MCTL_EVENTS_ENABLED` semantics per stream policy)
  or drop the stream from the `mctl-events-policy` ConfigMap. Events are
  reference-only and disposable, so dropping them loses no canonical state.
- Browser: nothing to roll back. `DEFER_BROWSER` builds nothing.
