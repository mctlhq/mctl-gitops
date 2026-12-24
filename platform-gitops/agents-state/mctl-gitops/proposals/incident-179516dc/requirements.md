# Requirements: incident-179516dc

## Incident
- ID: 9e873668-8e90-47c4-acaf-1dea179516dc
- Tenant: admins
- Service: monitoring-kube-state-metrics
- Alert: KubeJobFailed (type: generic)
- Created: 2026-12-14T23:17:45Z

### Summary
```
Job failed to complete.
```

## Evidence
### Labels
```
alertname: KubeJobFailed
namespace: admins
job_name: mctl-products-verify
severity: warning
```

### Log Snippet
```
Log fetch failed: service not found: monitoring-kube-state-metrics (workspace "admins").
No logs available. The service label names the metrics reporter, not the failing workload.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
