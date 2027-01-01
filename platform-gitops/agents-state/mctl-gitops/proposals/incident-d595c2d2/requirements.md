# Requirements: incident-d595c2d2

## Incident
- ID: b81448ba-fb70-4c3d-8035-c8b2d595c2d2
- Tenant: labs
- Service: mctl-telegram
- Alert: MctlTelegramSessionBorrowSlowBurn (generic)
- Created: 2026-12-25T04:36:43.756436Z

### Summary
```
mctl-telegram: session borrow slow burn (6x, 6h)
```

## Evidence
### Labels
```
source: alertmanager
type: generic
tenant: labs
severity: warning
status: escalated
confidence: LOW
```

### Log Snippet
```
Last 50 lines from labs/mctl-telegram (05:06Z-05:11Z) contain only INFO entries:
"mcp tool call" status=ok (get_messages, search_messages, get_unread_messages, list_dialogs)
"oauth: token refresh_token grant" (normal)
"idle telegram client, closing" user_id=1046638 (normal idle reaping)
"oauth: callback request rejected" reason=unknown_state probe=canary (canary probe, expected)
No ERROR or WARN lines, no Pool.Borrow failures, no FLOOD_WAIT lines in this window.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
