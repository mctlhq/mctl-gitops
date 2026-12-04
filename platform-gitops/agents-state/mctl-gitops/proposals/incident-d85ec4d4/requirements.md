# Requirements: incident-d85ec4d4

## Incident
- ID: 0e9a6e7f-3105-4dae-ae8e-73d1d85ec4d4
- Tenant: labs
- Service: mctl-alice
- Alert: MctlAliceWatchdogAbsent (type: generic)
- Created: 2026-12-04T16:31:13Z

### Summary
```
Socket watchdog is not keeping the socket on
```

## Evidence
### Labels
```
source: alertmanager
severity: warning
alertgroup: mctl.alice.watchdog
service: mctl-alice
namespace: labs
mode: keep-on
```

### Log Snippet
```
Pod labs-mctl-alice-base-service-58d65cc7f7-mwzkj is Running/ready, 0 restarts, image tag 2.22.0.
Last 50 log lines are only http access logs (GET /mcp 200, POST /mcp 200, tool_call alice_get_device_state is_error=false).
No watchdog startup or watchdog_disabled_invalid_config line appears in that window.
ArgoCD app labs-mctl-alice: syncStatus=Synced, health=Degraded
ArgoCD message: Caused by external-secrets.io/ExternalSecret:labs/labs-mctl-alice-watchdog
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
- WHEN the change is applied THEN ArgoCD app labs-mctl-alice reports Healthy.
