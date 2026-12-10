# Requirements: incident-23a75998

## Incident
- ID: 888e9890-6e49-4fd7-b87f-6f8323a75998
- Tenant: labs
- Service: mctl-telegram
- Alert: HighToolLatency (tool=get_media), type generic
- Created: 2026-12-03T21:28:39Z

### Summary
```
mctl-telegram: get_media calls are slow without a flood wait
```

## Evidence
### Labels
```
severity: warning
status: escalated
source: alertmanager
confidence: LOW
```

### Log Snippet
Logs for labs/mctl-telegram, last 2 hours (21:56Z to 22:11Z), 50 lines read. All
"mcp tool call" entries show status ok (get_messages, list_dialogs, edit_message,
send_message, get_unread_messages). No get_media calls, no errors, no FLOOD_WAIT,
no reconnect, DC migration or RPC_CALL_FAIL lines. Only routine INFO lines such as
idle telegram client closing, OAuth refresh grants and canary OAuth probes.

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
