# Requirements: incident-81cffae1

## Incident
- ID: 193209da-bc2f-42bc-84a7-fba181cffae1
- Tenant: labs
- Service: grafana-mcp
- Alert: pod_crashloop (alertmanager)
- Created: 2026-12-22T23:11:45Z

### Summary
```
Pod has been in a non-ready state for more than 15 minutes.
```

## Evidence
### Labels
```
source: alertmanager
type: pod_crashloop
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
