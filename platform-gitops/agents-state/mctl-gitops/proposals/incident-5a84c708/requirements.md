# Requirements: incident-5a84c708

## Incident
- ID: 5361aaf0-7dc0-4f8e-a0eb-a23b5a84c708
- Tenant: labs
- Service: mctl-telegram
- Alert: MctlTelegramOAuthAvailabilityFastBurn
- Created: 2026-12-03T14:12:43.740489Z

### Summary
```
mctl-telegram: OAuth token endpoint fast burn (14.4x, 1h)
```

## Evidence
### Labels
```
severity: critical
source: alertmanager
type: generic
tenant: labs
service: (empty on incident; alert job labs-mctl-telegram-base-service)
```

### Log Snippet
```
2026-12-03T15:10:03Z INFO oauth: callback request rejected route=/oauth/telegram/callback reason=unknown_state prefetch=false probe=canary
2026-12-03T15:00:07Z INFO oauth: callback request rejected route=/oauth/telegram/callback reason=unknown_state prefetch=false probe=canary
2026-12-03T14:50:04Z INFO oauth: callback request rejected route=/oauth/telegram/callback reason=unknown_state prefetch=false probe=canary
2026-12-03T15:10:22Z WARN human input poll actor failed user_id=1 outcome=error
```
Pod labs-mctl-telegram-base-service-54f5bf5cf7-stllh: Running, ready, 0 restarts, image ghcr.io/mctlhq/mctl-telegram:0.161.0, started 2026-12-03T13:18:19Z, limits 1 CPU / 2Gi.

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
