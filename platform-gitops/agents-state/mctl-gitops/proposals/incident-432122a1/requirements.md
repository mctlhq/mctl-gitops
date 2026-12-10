# Requirements: incident-432122a1

## Incident
- ID: 22c2e475-8fa6-445e-8887-d8f2432122a1
- Tenant: forgejo
- Service: monitoring-kube-state-metrics
- Alert: KubeJobFailed (type: generic)
- Created: 2026-12-01T18:47:45Z

### Summary
```
Job failed to complete.
```

## Evidence
### Labels
```
alertname: KubeJobFailed
severity: warning
alertgroup: kubernetes-apps
namespace: forgejo
job_name: forgejo-reconcile-29935830
```

### Log Snippet
```
mctl_get_service_logs failed: tenant not found: forgejo (no service logs available;
the service label is only the kube-state-metrics reporter, not the failing workload)
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
