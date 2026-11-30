# Requirements: incident-bf0a998e

## Incident
- ID: 07a9b828-613b-4b07-bf93-e659bf0a998e
- Tenant: labs
- Service: monitoring-kube-state-metrics
- Alert: KubeQuotaFullyUsed (type: generic)
- Created: 2026-11-29T17:31:44.94379Z

### Summary
```
Namespace quota is fully used.
```

## Evidence
### Labels
```
alertname: KubeQuotaFullyUsed
resourcequota: labs-quota
namespace: labs
resource: services
```

### Log Snippet
```
No logs available: mctl_get_service_logs returned "service not found: monitoring-kube-state-metrics (workspace labs)". The service label only identifies the kube-state-metrics exporter that reports the quota metric.
Observed resource usage (mctl_get_resource_usage, labs): services used 25 / allocated 25; pods 22/30; limits.memory 13056Mi/16Gi; limits.cpu 11950m/20; requests.cpu 2650m/4; requests.memory 5Gi/7Gi; PVCs 1/2.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
