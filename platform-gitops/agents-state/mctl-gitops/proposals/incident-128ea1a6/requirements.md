# Requirements: incident-128ea1a6

## Incident
- ID: 791f9b11-ed33-40e3-b5a6-fd91128ea1a6
- Tenant: photos
- Service: monitoring-kube-state-metrics
- Alert: KubeQuotaFullyUsed (type: generic)
- Created: 2026-12-24T11:12:44Z

### Summary
```
Namespace quota is fully used.
```

## Evidence
### Labels
```
alertgroup: kubernetes-resources
namespace: photos
resourcequota: photos
resource: persistentvolumeclaims
severity: info (ticket lists warning)
```

### Log Snippet
```
No logs available. mctl_get_service_logs, mctl_get_resource_usage and
mctl_list_namespace_events all returned "tenant not found: photos".
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
