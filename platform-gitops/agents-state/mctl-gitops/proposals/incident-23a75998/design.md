# Design: incident-23a75998

## Confidence: LOW

## Diagnosis
HighToolLatency fired at 21:28Z because 5.556% of get_media calls in the last hour
exceeded 5s after flood waits were subtracted, over a sample of at least 20 calls
(the ratio equals 1/18, 2/36 or 3/54, so likely one to three slow calls). The
mctl-agent diagnosis was LOW confidence and not fixable. Independent observation
confirms nothing actionable: current service logs (21:56Z to 22:11Z) show only ok
calls and no errors, reconnects or flood waits, no get_media calls appear in the
window, and there was no deploy or config change in the preceding hours. Likely
causes (Telegram DC migration for media, upstream MTProto latency, large files)
are not controlled by values.yaml. The incident is most likely a transient burst
that has already passed.

## Proposed Fix
No change to values.yaml, image tag, resources or alert rules is supported by the
evidence. The implementer should verify before changing anything:
1. Check the HighToolLatency rule for tool=get_media in the mctl-telegram alert
   rules in mctl-gitops. If the 5s threshold is applied to all media sizes, consider
   (only if the rule is clearly size-agnostic) raising the threshold or the
   minimum-call floor for get_media. Do not apply this unless the rule is found
   and the change is a single field.
2. If no such rule is found or the change is not clearly justified, make no
   change and note that in the PR or close the proposal as no-op.

## Scope
Minimal. At most a single threshold field in the get_media latency alert rule.
