# Requirements: incident-0a3e5cb1

## Incident
- ID: c9e74217-aedd-4f78-bbc3-49450a3e5cb1
- Tenant: labs
- Service: grafana-mcp
- Alert: pod_crashloop (alertmanager)
- Created: 2026-12-22T23:26:45Z

### Summary
```
Pod is crash looping.
```

## Evidence
### Labels
```
source: alertmanager
type: pod_crashloop
severity: critical
tenant: labs
service: grafana-mcp
```

### Log Snippet
```
base-service (envoy): caught ENVOY_SIGTERM  (repeated roughly every 2 minutes, restart count 19)
base-service (envoy): no configured limit to the number of allowed active downstream connections (warning only)
Pod state mcp-grafana: waiting, CreateContainerConfigError: secret "grafana-mcp-secrets" not found
Event ExternalSecret labs-grafana-mcp-base-service: error retrieving secret at .data[0], key: teams/labs/grafana-mcp, err: Secret does not exist
Event: Startup probe failed: HTTP probe failed with statuscode: 503
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
