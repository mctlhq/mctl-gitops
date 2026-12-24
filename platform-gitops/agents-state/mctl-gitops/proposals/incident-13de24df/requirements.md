# Requirements: incident-13de24df

## Incident
- ID: 9bbe36ef-2be3-4338-99f4-b9f013de24df
- Tenant: labs
- Service: grafana-mcp
- Alert: argocd_app_degraded (polling)
- Created: 2026-12-22T22:56:52Z

### Summary
```
ArgoCD app labs-grafana-mcp health: Degraded
```

## Evidence
### Labels
```
source: polling
type: argocd_app_degraded
severity: warning
tenant: labs
service: grafana-mcp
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
