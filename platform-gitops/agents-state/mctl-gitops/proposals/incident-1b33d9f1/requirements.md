# Requirements: incident-1b33d9f1

## Incident
- ID: bcf9a88d-f7da-46ff-836a-bf071b33d9f1
- Tenant: labs
- Service: grafana-mcp
- Alert: generic (alertmanager)
- Created: 2026-12-22T23:21:45Z

### Summary
```
Deployment has not matched the expected number of replicas.
```

## Evidence
### Labels
```
source: alertmanager
type: generic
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
