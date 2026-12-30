# Requirements: incident-a7096856

## Incident
- ID: 0c6593ea-a2e6-4a4e-a41c-bac8a7096856
- Tenant: labs
- Service: monitoring-kube-state-metrics
- Alert: KubeQuotaAlmostFull (type: generic)
- Created: 2026-12-30T08:41:44.935002Z

### Summary
```
Namespace quota is going to be full.
```

## Evidence
### Labels
```
tenant: labs
service: monitoring-kube-state-metrics
severity: warning
source: alertmanager
resourcequota: labs-quota
resource: limits.memory
```

### Log Snippet
```
No logs available: mctl_get_service_logs returned "service not found" for labs/monitoring-kube-state-metrics (it is the exporter reporting the metric, not a labs-tenant service).
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
