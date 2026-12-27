# Requirements: incident-fedf28e1

## Incident
- ID: 12ce7a6b-41ec-4c1c-908f-6fd5fedf28e1
- Tenant: labs
- Service: mctl-telegram
- Alert: MctlTelegramToolAvailabilitySlowBurn (generic)
- Created: 2026-12-27T03:02:43Z

### Summary
```
mctl-telegram: MCP tool availability slow burn (6x, 6h)
```

## Evidence
### Labels
```
severity: warning
source: alertmanager
tenant: labs
status: escalated
confidence: LOW
```

### Log Snippet
```
04:11:16Z WARN mcp tool call tool=search_messages user_id=545455 status=error reason=invalid_argument err="query is required"
04:10:56Z WARN mcp tool call tool=search_messages user_id=545455 status=error reason=telegram_error slo_status=caller_error err="MessagesSearch: rpcDoRequest: rpc error code 400: PEER_ID_INVALID"
04:10:56Z WARN mcp mtproto error tool=search_messages mtproto_code=PEER_ID_INVALID http_code=400
(all other lines in the last 50 are status=ok tool calls, workspace discovery, oauth refresh grants, idle client closes)
```

## Acceptance Criteria
- WHEN the 6h error window rolls past the earlier fast-burn episode THEN the alert stops firing for this tenant/service.
- WHEN caller-caused errors are classified correctly for the SLO THEN they do not count against availability.
