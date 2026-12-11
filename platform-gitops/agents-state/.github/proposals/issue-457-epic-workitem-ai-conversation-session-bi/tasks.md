# Tasks: issue-457-epic-workitem-ai-conversation-session-bi — revision 2

Scope: #457 is research artifacts in mctlhq/.github only. The investigator/approval park stays unchanged. Tasks 1–6 are a proposed documentation/fixture slice, not authorization to start an implementer. Tasks 7–9 are separately gated child handoffs; no real sessions, production, approvals, merges or deploys follow from this amendment.

- [ ] 1. Research report docs/spikes/workitem-session-bindings.md: pinned source inventory including actual GitOps SHA (or explicit unknown), evidence tags, host matrix, supported interfaces and separate verdicts EXTEND_COMPATIBLY / DEFER_BROWSER. Record original review findings P1-01..03 and P2-01..05 and how the revised design resolves each. Distinguish code/config from live evidence.
- [ ] 2. Stdlib reference model (docs/spikes/workitem-session-bindings/model.py): immutable routing owner, challenge/consent abstraction (not real cryptographic proof), separate legacy correlation and routing enrollment, explicit preference, expiry/revoke/epoch, immutable event target, durable claim state machine and admission fence. Model unknown on ambiguous external handoff; no retry/reselect. Simulate origin and loop suppression; no network or real session access.
- [ ] 3. Synthetic fixtures and tests in same directory, run python3 -I -m unittest discover docs/spikes/workitem-session-bindings; prove negative guards with mutation checks. Model transactions/crash interleavings explicitly; model PASS is not live adapter security.
- [ ] 4. Proposed-only SpikeDefinition and report link, no decision block or epic activation; validate roadmap schema.
- [ ] 5. One AGENTS.md spikes entry; no other instructions changed.
- [ ] 6. Child handoff: source-backed contract, dependency split, test matrix and review gates; record open trust/host proof and retention choices as unresolved, not approval. Browser feasibility remains a document in #194.
- [ ] 7. Future #1234, separate reviewed GO: authenticated enrollment challenge/consent and owner/device/session proof, explicit prefer/heartbeat/revoke/list, routing claims/admission API and retention, no new database, compatibility and rollback strategy. Keep legacy sil_ semantics unless separately reviewed monotonic revocation migration; no new permission or production activation. Source-backed schema/transaction and negative tests.
- [ ] 8. Future #1234 producer sub-slice (separate GO and decomposition if needed): WorkItem event identity and authenticated origin provenance, transactional outbox in same commit, reference-only schema/consumer parity, scoped topology, relay replay and retention. GitOps stream and ACL ownership explicit; no activation until approved.
- [ ] 9. Future #194, after reviewed API/producer contract: local Valkey/mock API and mock Claude/Codex adapters, delivery receipts/recovery, actual host fence feasibility and browser service-policy research against mocks only. Real local host access, browser pilot and production require separate GO. Native Events #432 independent.

## Acceptance matrix

| Case | Required result |
| --- | --- |
| T1 valid synthetic challenge + explicit owner consent | One binding, one selected target; replay is idempotent |
| T2 stolen session ID, forged device, reused/expired challenge, other principal same tuple | Refused; no ownership overwrite or disclosure |
| T3 legacy LinkSurface replay with changed actor/heartbeat | No change to routing consent/owner/epoch/preference |
| T4 two bindings, shuffled order and changed heartbeat | Explicit preference only; no implicit fallback |
| T5 concurrent consumers and preference change between reads | Same persisted target, one admission; no fan-out |
| T6 revoke/expiry/rotation before admission, local /clear before handoff | Refusal under revision/epoch fence; after admission separately report in-flight |
| T7 crash before/after handoff, lost ack, duplicate delivery, restart | At most one attempted handoff; unknown when ambiguous, reconcile not blind retry |
| T8 stale/future/malformed event, missing/unknown origin | No automatic wake; typed refusal/suppression |
| T9 self-origin, feedback cycle, heartbeat/ack events | Suppressed, bounded causal behavior |
| T10 wrong tenant/principal, revoked device/membership, failed store read | No delivery or existence leak; unknown explicit |
| T11 unsupported web/host or unprovable session control | Non-routable; notification fallback only |
| T12 retention horizon, tombstone, expiry without sweeper | Old events cannot re-arm; bounded storage and safe purge |
| T13 legacy delegation and rollback | Existing sil_ authority unaffected by routing; if coupled in future, old reader cannot resurrect revoked grant |
| T14 atomic mutation/outbox crash and relay retry | No lost committed event within retention, stable ID; no duplicate claim |
| T15 reference schema and ACL isolation | Reject free text, malformed versions, cross-tenant stream exposure; no session IDs in logs or URLs |
| T16 XACK vs durable receipt vs host ack | Distinct states; no model-file fake ack; no false external exactly-once |
| T17 no-op mock E2E | One synthetic event to one exact mock session, no real side effect |

Each authority, fencing, replay and rollback guard must be mutation-tested in the relevant child; synthetic model tests do not satisfy real PostgreSQL/host E2E. Record independent review and exact revision before any implementation GO.

## Rollback and governance

Revert documentation PR for #457 only; do not edit .status.yaml or approve from this PR. Future routing kill switch stops new admission, retains claims, tombstones and unknown outcomes; rollback must preserve revocation and dedupe invariants. No blind replays after restore. No rollback to an old authorization reader ignoring a shared revocation fence. Actual host/stream and deployment decisions remain separately gated.
