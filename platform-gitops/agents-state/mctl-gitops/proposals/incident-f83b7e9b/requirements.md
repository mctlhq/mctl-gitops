# Requirements: incident-f83b7e9b

## Incident
- ID: 5173aef8-5116-449e-82eb-a1d6f83b7e9b
- Tenant: admins
- Service: monitoring-kube-state-metrics
- Alert: KubeQuotaFullyUsed (type: generic)
- Created: 2026-12-14T23:15:45Z

### Summary
```
Namespace quota is fully used.
```

## Evidence
### Labels
```
alertname: KubeQuotaFullyUsed
namespace: admins
resourcequota: admins-quota
resource: services
severity: warning
```

### Log Snippet
```
Log fetch failed: service not found: monitoring-kube-state-metrics (workspace "admins").
No logs available. The service label names the metrics reporter, not the affected workload.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
