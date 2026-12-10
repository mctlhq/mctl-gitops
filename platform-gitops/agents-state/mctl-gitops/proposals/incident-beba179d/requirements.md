# Requirements: incident-beba179d

## Incident
- ID: 2bcc19a4-6200-4990-8c1c-6b0ebeba179d
- Tenant: platform
- Service: EdgeClassificationShadowOverdue
- Alert: EdgeClassificationShadowOverdue (alertgroup mctl.edge.classify)
- Created: 2026-12-10T00:01:40.004586Z

### Summary
```
The edge-classification shadow window has expired
```

## Evidence
### Labels
```
severity: warning
source: alertmanager
type: generic
tenant: platform
service: EdgeClassificationShadowOverdue
```

### Log Snippet
```
No service logs fetched: the "service" field is an alert name, not a workload, and the
escalated analysis states there is no namespace, pod or job label and no Kubernetes
workload to inspect.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
