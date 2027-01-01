# Requirements: incident-d5fc9826

## Incident
- ID: 9cdbd74e-3358-4752-bf09-a665d5fc9826
- Tenant: labs
- Service: mctl-telegram (ticket service field was empty; taken from the alert labels)
- Alert: MctlTelegramSessionBorrowFastBurn (alertgroup mctl-telegram-slo-burn)
- Created: 2026-12-27T00:19:43.749069Z

### Summary
```
mctl-telegram: session borrow fast burn (14.4x, 1h)
```

## Evidence
### Labels
```
source: alertmanager
type: generic
severity: critical
status: escalated
confidence: LOW
```

### Log Snippet
The last 50 log lines for labs/mctl-telegram (01:03Z to 01:11Z) were reviewed. They contain only INFO entries, no errors or warnings:
```
level=INFO msg="mcp tool call" tool=get_messages user_id=1 status=ok
level=INFO msg="mcp tool call" tool=list_dialogs user_id=6462 status=ok
level=INFO msg="oauth: token refresh_token grant" user_id=597681
level=INFO msg="idle telegram client, closing" user_id=902377
level=INFO msg="mcp workspace discovery" dashboard_listed=true
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
