# Requirements: incident-8976029b

## Incident
- ID: fa2a30cf-cf3b-4779-a74b-024d8976029b
- Tenant: labs
- Service: mctl-telegram
- Alert: MctlTelegramOAuthAvailabilitySlowBurn
- Created: 2026-11-29T05:04:43Z

### Summary
```
mctl-telegram: OAuth token endpoint slow burn (6x, 6h)
```

## Evidence
### Labels
```
severity: warning
alertgroup: mctl-telegram-slo-burn
namespace: labs
job: labs-mctl-telegram-base-service
```

Prior mctl-agent analysis (LOW confidence, fixable=false): 5xx rate on
/oauth/token and /oauth/telegram/callback was 9.74% over 6h against a 0.600%
threshold. Related incidents on 2026-11-28/29 mention outbound connection
resets to Telegram API IPs; this is correlation only and unconfirmed.

### Log Snippet
Service logs fetched at 2026-11-29T06:11Z (last 50 lines, about 12 minutes)
show no ERROR or WARN lines. All MCP tool calls report status ok and
refresh_token grants succeed. The only rejection-type lines are the canary
probe (mctl-telegram-canary/0.153.0), which every 10 minutes (06:00, 06:10)
starts an authorize request and then logs:
```
oauth: callback request rejected route=/oauth/telegram/callback reason=unknown_state prefetch=false probe=canary
```
Pod: labs-mctl-telegram-base-service-86986696f4-wnslt, a single pod, no restarts visible in logs.

## Acceptance Criteria
- WHEN the root cause is confirmed and addressed THEN the alert stops firing for labs/mctl-telegram.
- WHEN no 5xx source can be confirmed THEN no change is made and the finding is reported back.
