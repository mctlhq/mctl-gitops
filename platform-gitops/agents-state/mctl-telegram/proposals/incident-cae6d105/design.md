# Design: incident-cae6d105

## Confidence: LOW

## Diagnosis
The mctl-agent diagnosis found no deploy, quota, OOM or crash cause. The
service logs show a candidate: the only status=error lines in the recent
window are `save_draft:draft_exists` with `reason=refused` ("chat already
holds an unsent draft"), almost all from a single user_id (339540) calling
save_draft repeatedly. This is an expected, policy-driven refusal, not a
platform failure, but it is logged and apparently counted as a tool error.
If the availability SLI counts `status="error"` regardless of `reason`, a
single heavy caller can push the error rate over the 7.2% fast-burn
threshold (observed 7.295%). This is a hypothesis: the metric definition and
the 1h error breakdown were not available, and the logs cover only about one
minute. The earlier MTProto errors ('No workers running', RPC_CALL_FAIL) seen
on 2026-12-25 are not present in this window.

## Proposed Fix
Verify first, then change only if confirmed:
1. In mctl-telegram, find where the tool-call counter / availability SLI
   labels `status="error"` and `reason="refused"` (the `tool:reason` naming
   such as `save_draft:draft_exists`).
2. If refusals are counted as availability errors, exclude `reason="refused"`
   (client-side/expected outcomes) from the error numerator of the
   MctlTelegramToolAvailability SLI and burn-rate alert rules, the same way
   Pool.Borrow already excludes expected TTL expirations.
3. If refusals are already excluded, make no change and note in the PR that
   the cause is upstream/other; do not alter pool size, resources or image tag.

## Scope
Minimal. Only the SLI/alert expression (or the metric classification of
refused outcomes). No resource, image or secret changes.
