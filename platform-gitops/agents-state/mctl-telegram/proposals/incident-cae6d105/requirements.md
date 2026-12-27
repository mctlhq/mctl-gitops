# Requirements: incident-cae6d105

## Incident
- ID: 886da75b-e0e9-4386-bdc9-1945cae6d105
- Tenant: labs
- Service: mctl-telegram
- Alert: MctlTelegramToolAvailabilityFastBurn
- Created: 2026-12-26T23:40:43Z

### Summary
```
mctl-telegram: MCP tool availability fast burn (14.4x, 1h)
```

## Evidence
### Labels
```
alertgroup: mctl-telegram-slo-burn
job: labs-mctl-telegram-base-service
namespace: labs
severity: critical
```

### Log Snippet
```
{"level":"WARN","msg":"mcp tool call","tool":"save_draft:draft_exists","user_id":339540,"status":"error","reason":"refused","err":"chat already holds an unsent draft (663 UTF-16 units)"}
{"level":"WARN","msg":"mcp tool call","tool":"save_draft:draft_exists","user_id":339540,"status":"error","reason":"refused","err":"chat already holds an unsent draft (680 UTF-16 units)"}
{"level":"WARN","msg":"mcp tool call","tool":"save_draft:draft_exists","user_id":339540,"status":"error","reason":"refused","err":"chat already holds an unsent draft (653 UTF-16 units)"}
{"level":"INFO","msg":"mcp tool call","tool":"save_draft","user_id":339540,"status":"ok"}
{"level":"INFO","msg":"mcp tool call","tool":"get_messages","user_id":339540,"status":"ok"}
{"level":"INFO","msg":"mcp tool call","tool":"get_media","user_id":1158003,"status":"ok"}
```
Observed in the last ~50 log lines (00:10:20Z to 00:11:27Z): roughly 12 of 50
lines are status=error, all of them save_draft:draft_exists with
reason=refused, all from user_id 339540. No MTProto, pool, or crash errors
were present in this window.

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
