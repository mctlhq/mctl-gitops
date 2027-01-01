# Requirements: incident-6ea15b71

## Incident
- ID: 2a33a9b0-8299-4b01-9cf7-f2bb6ea15b71
- Tenant: labs
- Service: labs-mctl-alice
- Alert: argocd_app_degraded
- Created: 2026-12-14T00:18:20.449484Z

### Summary
```
ArgoCD application labs-mctl-alice has been Degraded for 30m
```

## Evidence
### Labels
```
source: alertmanager
severity: warning
status: escalated
confidence: LOW
```

### Log Snippet
```
Service logs (last ~50 lines) show only healthy traffic: GET /mcp 200, POST 401 from unauthenticated clients.
{"reason":"no_connectivity_state","level":"warn","msg":"watchdog_check_failed"} at 2026-12-14T01:08:52Z
{"level":"info","msg":"watchdog_recovered"} at 2026-12-14T01:09:49Z
Pod labs-mctl-alice-base-service-7cf6f7f44f-t4lqr: Running, ready, 0 restarts.
ArgoCD status: health=Degraded, sync=Synced, message="Caused by external-secrets.io/ExternalSecret:labs/labs-mctl-alice-dialogs"
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
