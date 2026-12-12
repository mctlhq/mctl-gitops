# Requirements: incident-225b2add

## Incident
- ID: 214834f8-0986-44a0-b9e2-1284225b2add
- Tenant: admins-preview
- Service: monitoring-kube-state-metrics
- Alert: KubeQuotaFullyUsed (generic)
- Created: 2026-12-12T15:00:45Z

### Summary
```
Namespace quota is fully used.
```

## Evidence
### Labels
```
severity: warning
source: alertmanager
resourcequota: admins-preview-quota
resource: requests.memory
```

### Log Snippet
```
No logs available: mctl_get_service_logs returned "tenant not found: admins-preview".
Observed state instead (mctl_list_previews, team admins): two live mctl-web previews
in namespace admins-preview: preview-mctl-web-033ae1 (created 14:39:49Z) and
preview-mctl-web-574e73 (created 14:43:18Z), both 1/1 ready.
Observed state (mctl_get_resource_usage, team admins): requests.memory used 2032Mi of 3Gi
allocated for the admins tenant; pods 13 of 16.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
