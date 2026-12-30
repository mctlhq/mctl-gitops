# Requirements: incident-2da62c19

## Incident
- ID: 796adcac-63fe-428b-8489-4e1a2da62c19
- Tenant: labs
- Service: monitoring-kube-state-metrics
- Alert: KubeQuotaFullyUsed (type: generic)
- Created: 2026-12-30T08:41:45.002278Z

### Summary
```
Namespace quota is fully used.
```

## Evidence
### Labels
```
tenant: labs
service: monitoring-kube-state-metrics
severity: warning
source: alertmanager
resourcequota: labs-quota
resource: persistentvolumeclaims
```

### Log Snippet
```
No logs available: mctl_get_service_logs returned "service not found" for labs/monitoring-kube-state-metrics (it is the exporter reporting the metric, not a labs-tenant service).
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
