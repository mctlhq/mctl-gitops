# Design: incident-32a85080

## Confidence: LOW

## Diagnosis
The alert is an SLO slow-burn (warning, ticket-only): 5xx rate on /oauth/token and /oauth/telegram/callback was 1.141% over 6h versus a 0.6% threshold. The service logs from the last ~13 minutes (single pod labs-mctl-telegram-base-service-86558795c8-mbvwk) show only INFO lines, successful refresh_token grants and successful tool calls; no 5xx, errors or restarts are visible. The service appears currently healthy, so the burn was likely concentrated earlier in the 6h window (prior incidents mention intermittent egress resets to Telegram API, unconfirmed). The only OAuth rejections visible are canary probes hitting /oauth/telegram/callback with reason=unknown_state, logged at INFO; it is not established whether these count as 5xx in the SLO metric. No values.yaml-level cause was observed.

## Proposed Fix
No configuration change is justified by the evidence. The implementer should NOT edit any values.yaml, alert rule or resource limit unless verification shows otherwise. Verify first:
1. Check the SLO alert rule for MctlTelegramOAuthAvailabilitySlowBurn and whether the canary unknown_state rejections are returned as 4xx or 5xx. If they are 5xx, the canary expectation or the status code mapping is the cause (a code change in mctl-telegram, outside this repo).
2. If the 6h error rate has already fallen below 0.6%, take no action.

## Scope
Minimal. Make no change unless step 1 identifies a specific rule or field. If nothing is found, close with no diff.
