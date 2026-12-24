# Requirements: incident-0e77fa0f

## Incident
- ID: 12bb4c18-1e34-4112-8668-9c570e77fa0f
- Tenant: labs
- Service: labs-grafana-mcp
- Alert: argocd_app_degraded (alertmanager)
- Created: 2026-12-22T23:26:20Z

### Summary
```
ArgoCD application labs-grafana-mcp has been Degraded for 30m
```

## Evidence
### Labels
```
source: alertmanager
type: argocd_app_degraded
severity: warning
tenant: labs
service: labs-grafana-mcp
```

### Log Snippet
```
base-service (envoy): caught ENVOY_SIGTERM  (repeated roughly every 2 minutes)
Pod state mcp-grafana: waiting, CreateContainerConfigError: secret "grafana-mcp-secrets" not found
Event ExternalSecret labs-grafana-mcp-base-service: error retrieving secret at .data[0], key: teams/labs/grafana-mcp, err: Secret does not exist
Event: Startup probe failed: HTTP probe failed with statuscode: 503
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
