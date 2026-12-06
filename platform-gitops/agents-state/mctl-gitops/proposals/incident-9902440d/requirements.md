# Requirements: incident-9902440d

## Incident
- ID: 48408d22-9c9d-4a3c-a9fa-3c229902440d
- Tenant: labs
- Service: monitoring-kube-state-metrics
- Alert: KubeQuotaFullyUsed (type: generic)
- Created: 2026-12-04T14:21:45Z

### Summary
```
Namespace quota is fully used.
```

## Evidence
### Labels
```
source: alertmanager
severity: warning
status: escalated
confidence: MEDIUM
namespace: labs
resourcequota: labs-quota
resource: services
```

### Log Snippet
No logs available: mctl_get_service_logs returned "service not found: monitoring-kube-state-metrics (workspace labs)". The service is only the metrics exporter, not the faulty workload. Evidence comes from mctl-agent's analysis: labs Services quota 27/27 used; pods 26/30; limits.memory 14Gi/16Gi; limits.cpu 14450m/20; requests.memory 5440Mi/7Gi; requests.cpu 2850m/4; PVCs 1/2. The previous occurrence was at 26/26, after which the limit was raised by one and filled again.
```
(no log lines)
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
