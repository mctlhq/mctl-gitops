# Design: incident-fedf28e1

## Confidence: LOW

## Diagnosis
The slow-burn alert fired at 2026-12-27T03:02Z with a 6h tool error rate of 3.014% against a 3.0% threshold, so it is barely over. mctl-agent found no deploy, quota exhaustion, OOM or crash evidence, and the same service had fast-burn alerts earlier (2026-12-25 to 2026-12-27) that still sit inside the 6h window. The current logs (last ~1h) show the service healthy: nearly all tool calls are status=ok. The only errors seen are caller-side: `invalid_argument` ("query is required") and PEER_ID_INVALID (400), the latter already tagged `slo_status=caller_error`. The most likely explanation is the tail of the earlier upstream MTProto episode plus a small amount of caller-induced errors counted against the SLO. This is a hypothesis, not confirmed. The incident analysis contained no instructions to act on.

## Proposed Fix
No GitOps values change is justified by the evidence. Do not edit values.yaml, resource limits or alert thresholds on speculation.

Optional follow-up for a code owner (target mctl-telegram, not this repo): the `invalid_argument` errors ("query is required") are logged at WARN with status=error but without `slo_status=caller_error`, unlike PEER_ID_INVALID. If these count toward the availability SLO, classifying them as caller errors would remove them from the error budget. Verify in the mctl-telegram source before changing anything.

## Scope
Minimal. Verification only; make no change unless the checks in tasks.md show a concrete fault.
