# Requirements: incident-4d3ebcd3

## Incident
- ID: 3f978d2a-0c85-4bd0-8721-d39b4d3ebcd3
- Tenant: platform
- Service: MctlTelegramConnectorNoFirstCall
- Alert: MctlTelegramConnectorNoFirstCall (type generic, severity warning)
- Created: 2026-12-05T05:08:39.945531Z

### Summary
```
mctl-telegram: chatgpt connectors get tokens but never make a call
```

## Evidence
### Labels
```
source: alertmanager
type: generic
status: escalated
confidence: LOW
```

### Log Snippet
Logs from labs/mctl-telegram (pod labs-mctl-telegram-base-service-58855bddd-ld969), 06:05-06:11Z:
```
06:11:35 INFO mcp tool call tool=get_messages user_id=507248 status=ok
06:08:46 WARN mcp tool call tool=list_dialogs user_id=546115 status=error reason=no_session err="no active session"
06:10:03 INFO get_my_identity: answered user_id=546115 connected=false
06:10:02 INFO oauth: token refresh_token grant client_id=https://chatgpt.com/oauth/pXY-eczgVg4U/client.json user_id=546115
06:06:48 INFO oauth: token authorization_code grant user_agent=openai-connectors-oauth/1.0 client_id=https://chatgpt.com/oauth/pXY-eczgVg4U/client.json user_id=313989
06:06:33 INFO oauth: cimd client admitted client_id=https://chatgpt.com/oauth/pXY-eczgVg4U/client.json allow_entry=chatgpt.com mapped=true
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
