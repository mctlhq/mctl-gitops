# Requirements: incident-9ef48ca3

## Incident
- ID: e2e1f9ef-a504-4b91-bbba-17e89ef48ca3
- Tenant: monitoring
- Service: prometheus-pushgateway
- Alert: MctlTelegramCanaryFailing (type: generic)
- Created: 2026-12-05T16:41:22Z

### Summary
```
mctl-telegram canary probe has been failing for ~25 minutes
```

## Evidence
### Labels
```
job: mctl_telegram_canary
service: mctl-telegram
exported_service: prometheus-pushgateway
namespace: monitoring
severity: critical
```

### Log Snippet
Logs of labs/mctl-telegram (pod labs-mctl-telegram-base-service-854d7cb9c-xl22r), canary-related lines only. The monitoring/prometheus-pushgateway logs were not readable (tenant not found).
```
17:10:03.765Z INFO oauth: authorize request user_agent=mctl-telegram-canary/0.162.4 client_id=mctl_self_connect redirect_uri=https://tg.mctl.ai/telegram/connect/done
17:10:03.827Z INFO oauth: callback request rejected route=/oauth/telegram/callback reason=unknown_state probe=canary
17:10:03.542Z WARN mcp tool call tool=list_dialogs user_id=6462 status=error reason=no_session err="no active session"
17:10:03.622Z WARN mcp tool call tool=get_unread_messages user_id=6462 status=error reason=no_session err="no active session"
17:00:03.868Z WARN mcp tool call tool=list_dialogs user_id=6462 status=error reason=no_session err="no active session"
17:00:03.921Z WARN mcp tool call tool=get_unread_messages user_id=6462 status=error reason=no_session err="no active session"
17:00:04.165Z INFO oauth: authorize request user_agent=mctl-telegram-canary/0.162.4 client_id=mctl_self_connect
17:00:04.203Z INFO oauth: callback request rejected route=/oauth/telegram/callback reason=unknown_state probe=canary
```
All other users' tool calls in the same window (get_messages, list_dialogs, get_unread_messages, token refreshes) returned status ok.

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
