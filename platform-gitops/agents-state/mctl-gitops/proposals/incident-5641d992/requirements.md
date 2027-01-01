# Requirements: incident-5641d992

## Incident
- ID: d5929001-d388-4060-8663-22495641d992
- Tenant: admins-preview
- Service: monitoring-kube-state-metrics
- Alert: KubeQuotaFullyUsed (generic)
- Created: 2026-12-17T00:07:44.95017Z

### Summary
```
Namespace quota is fully used.
```

## Evidence
### Labels
```
alertgroup: kubernetes-resources
namespace: admins-preview
resourcequota: admins-preview-quota
resource: requests.memory
alert severity label: info
```

### Log Snippet
```
No logs available: mctl_get_service_logs returned "tenant not found: admins-preview".
The namespace is a preview namespace, not a tenant. monitoring-kube-state-metrics is only the metric reporter.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
