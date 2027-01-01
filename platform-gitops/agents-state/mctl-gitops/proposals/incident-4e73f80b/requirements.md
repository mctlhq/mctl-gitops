# Requirements: incident-4e73f80b

## Incident
- ID: e43b9bbc-368a-471d-9329-719e4e73f80b
- Tenant: labs
- Service: mctl-telegram (ticket service field was empty; inferred from alert group and job labs-mctl-telegram-base-service)
- Alert: HighToolLatency (type: generic, source: alertmanager)
- Created: 2026-12-26T10:54:39.949618Z

### Summary
```
mctl-telegram: send_message:sent calls are slow without a flood wait
```

## Evidence
### Labels
```
tenant: labs
service: (empty)
severity: warning
source: alertmanager
type: generic
confidence (mctl-agent): LOW
```

### Log Snippet
Recent labs/mctl-telegram logs (last 50 lines, 12:07-12:11Z) show only INFO lines, no errors, reconnects, migrate errors or flood waits:
```
level=INFO msg="mcp tool call" tool=send_message:sent user_id=1046638 status=ok (12:09:26Z)
level=INFO msg="mcp tool call" tool=list_dialogs status=ok (12:11:30Z)
level=INFO msg="mcp tool call" tool=get_messages status=ok (12:11:17Z)
level=INFO msg="mcp tool call" tool=search_messages status=ok (12:11:15Z)
level=INFO msg="idle telegram client, closing" user_id=9980
```
The logs carry no per-call duration, so slow calls cannot be seen in them.

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
