# Requirements: incident-adbe5031

## Incident
- ID: 563f03f5-34e8-4961-b86b-c2a6adbe5031
- Tenant: zitadel
- Service: monitoring-kube-state-metrics
- Alert: KubeJobFailed (type: generic)
- Created: 2027-01-01T21:36:45Z

### Summary
```
Job failed to complete.
```

## Evidence
### Labels
```
alertname: KubeJobFailed
namespace: zitadel
job_name: zitadel-iac-29973317
severity: warning
service: monitoring-kube-state-metrics
```

### Log Snippet
```
No logs available: mctl_get_service_logs returned "tenant not found: zitadel" for service monitoring-kube-state-metrics.
The prior mctl-agent analysis reports no failure reason, no ArgoCD status and no related deploys in the audit log.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
