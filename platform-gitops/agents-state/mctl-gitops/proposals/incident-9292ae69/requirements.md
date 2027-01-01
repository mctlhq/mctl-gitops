# Requirements: incident-9292ae69

## Incident
- ID: c006005b-c730-4c61-b0fd-8e4b9292ae69
- Tenant: photos
- Service: monitoring-kube-state-metrics
- Alert: KubeQuotaFullyUsed (type: generic)
- Created: 2027-01-01T21:36:45Z

### Summary
```
Namespace quota is fully used.
```

## Evidence
### Labels
```
alertname: KubeQuotaFullyUsed
namespace: photos
resourcequota: photos
resource: persistentvolumeclaims
severity: warning
service: monitoring-kube-state-metrics
```

### Log Snippet
```
No logs available: mctl_get_service_logs returned "tenant not found: photos" for service monitoring-kube-state-metrics.
The prior mctl-agent analysis reports the PVC count quota at 100%, no pending pods shown, and the alert re-firing after an earlier resolve.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
