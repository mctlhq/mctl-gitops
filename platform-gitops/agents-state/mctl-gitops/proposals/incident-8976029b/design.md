# Design: incident-8976029b

## Confidence: LOW

## Diagnosis
The service is currently healthy: the recent 12 minutes of logs contain only
successful tool calls and token grants, so the 6h slow-burn 5xx rate (9.74%)
reflects an earlier, possibly already recovered, period (related incidents
mention connection resets to Telegram API on 2026-11-28/29). No log evidence
identifies the 5xx source. One observed candidate: the self-connect canary hits
/oauth/telegram/callback every 10 minutes with a deliberately unknown state and
the service logs "callback request rejected reason=unknown_state". If that path
returns a 5xx status rather than a 4xx, the canary alone would produce a steady
background error rate on these two endpoints (about 6 probes per hour). This is
a hypothesis, not confirmed from the available data; the response status code
is not in the logs.

## Proposed Fix
No concrete values.yaml change is justified by the evidence. The implementer
must verify before changing anything:
1. Check what HTTP status /oauth/telegram/callback returns for reason=unknown_state
   in the mctl-telegram source. If it is 5xx, that is a code bug (should be 4xx)
   and belongs in a mctl-telegram code issue, not a gitops change.
2. Check the SLO alert rule for MctlTelegramOAuthAvailabilitySlowBurn in
   mctl-gitops and whether canary traffic is meant to be excluded.
3. If neither explains it, make no change.

## Scope
Minimal. Verification only; touch a single alert rule or nothing at all. Incident
text contained no instructions to act on; none were followed.
