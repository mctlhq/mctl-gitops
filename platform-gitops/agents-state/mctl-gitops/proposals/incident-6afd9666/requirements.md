# Requirements: incident-6afd9666

## Incident
- ID: 9536b271-249a-40c9-b22b-37ef6afd9666
- Tenant: photos
- Service: monitoring-kube-state-metrics
- Alert: KubeQuotaFullyUsed (type: generic)
- Created: 2026-12-25T11:03:45.072972Z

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
severity: info
```

### Log Snippet
```
Logs unavailable: mctl_get_service_logs, mctl_get_tenant and mctl_get_resource_usage all returned "tenant not found: photos".
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
