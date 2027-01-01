# Requirements: incident-e72465fa

## Incident
- ID: fbd092ec-35a0-4c8e-b516-6a77e72465fa
- Tenant: zitadel
- Service: monitoring-kube-state-metrics
- Alert: KubeJobFailed (type: generic)
- Created: 2026-12-27T19:36:45Z

### Summary
```
Job failed to complete.
```

## Evidence
### Labels
```
alertname: KubeJobFailed
alertgroup: kubernetes-apps
severity: warning
job_name: zitadel-iac-29973317
namespace: zitadel
```

### Log Snippet
```
No logs available: mctl_get_service_logs returned "tenant not found: zitadel"
for both zitadel/zitadel and zitadel/monitoring-kube-state-metrics.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
