# Requirements: incident-3609e9bd

## Incident
- ID: 338722aa-434a-4b8a-9f7b-cfbf3609e9bd
- Tenant: labs
- Service: labs-mctl-telegram
- Alert: argocd_app_degraded
- Created: 2026-12-05T16:42:20.362181Z

### Summary
```
ArgoCD application labs-mctl-telegram has been Degraded for 30m
```

## Evidence
### Labels
```
source: alertmanager
type: argocd_app_degraded
severity: warning
status: escalated
confidence: LOW
analysis: skill argocd_sync_failed produced a LOW-confidence diagnosis with fixable=false; no PR created
```

### Log Snippet
Service pod logs (last ~50 lines) show a healthy server: the pod is Running/Ready with 0 restarts, MCP tool calls return status ok. The only relevant lines are the canary login-path probe and an unrelated per-user no_session warning:
```
level=INFO msg="oauth: authorize request" user_agent=mctl-telegram-canary/0.162.4 client_id=mctl_self_connect redirect_uri=https://tg.mctl.ai/telegram/connect/done
level=INFO msg="oauth: callback request rejected" route=/oauth/telegram/callback reason=unknown_state probe=canary
level=WARN msg="mcp tool call" tool=list_dialogs user_id=6462 status=error reason=no_session err="no active session"
level=WARN msg="mcp tool call" tool=get_unread_messages user_id=6462 status=error reason=no_session err="no active session"
```
Kubernetes events (labs namespace, last hour): every 10 minutes Job labs-mctl-telegram-canary-<N> reports BackoffLimitExceeded (Failed) for 16:20, 16:30, 16:40, 16:50, 17:00, 17:10 UTC.
ArgoCD: syncStatus Synced, health Degraded, message "Caused by batch/CronJob:labs/labs-mctl-telegram-canary".

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
- WHEN the canary CronJob runs THEN its Job completes successfully, or the CronJob no longer drives the ArgoCD application to Degraded.
