# Requirements: incident-f8c87f97

## Incident
- ID: f692a770-6a9d-4b49-aeb7-ea9af8c87f97
- Tenant: labs
- Service: mctl-telegram
- Alert: MctlTelegramOAuthAvailabilitySlowBurn
- Created: 2026-12-03T14:11:43.852293Z

### Summary
```
mctl-telegram: OAuth token endpoint slow burn (6x, 6h)
```

## Evidence
### Labels
```
severity: warning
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
