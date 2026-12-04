# Requirements: incident-a32d480a

## Incident
- ID: 569380a1-4791-441a-9dd2-cef9a32d480a
- Tenant: labs
- Service: mctl-telegram (incident service field was empty)
- Alert: MctlTelegramToolAvailabilityFastBurn (type: generic)
- Created: 2026-12-04T14:22:43Z

### Summary
```
mctl-telegram: MCP tool availability fast burn (14.4x, 1h)
```

## Evidence
### Labels
```
source: alertmanager
severity: critical
status: escalated
confidence: LOW
```

### Log Snippet
Logs for labs/mctl-telegram fetched at 2026-12-04T15:11Z (last 50 lines, covering about 15:00-15:11Z). Every "mcp tool call" line in that window has status=ok; no error, flood-wait or deadline-exceeded lines were present. Excerpt:
```
{"time":"2026-12-04T15:11:17.94Z","level":"INFO","msg":"mcp tool call","tool":"get_messages","user_id":1,"status":"ok"}
{"time":"2026-12-04T15:10:03.79Z","level":"INFO","msg":"mcp tool call","tool":"list_dialogs","user_id":6462,"status":"ok"}
{"time":"2026-12-04T15:06:43.33Z","level":"INFO","msg":"mcp tool call","tool":"list_dialogs","user_id":552339,"status":"ok"}
{"time":"2026-12-04T15:00:46.87Z","level":"INFO","msg":"mcp tool call","tool":"send_message:sent","user_id":421391,"status":"ok"}
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
