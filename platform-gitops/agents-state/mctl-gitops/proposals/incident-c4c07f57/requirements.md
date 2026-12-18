# Requirements: incident-c4c07f57

## Incident
- ID: c8e13245-a438-434f-946d-4ea1c4c07f57
- Tenant: admins-preview
- Service: monitoring-kube-state-metrics
- Alert: KubeQuotaFullyUsed (type generic)
- Created: 2026-12-17T23:05:45Z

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
The namespace is a preview namespace of team admins, not a tenant.
Independent observation (mctl_list_previews, team admins): two mctl-web previews are live
in admins-preview, each 1/1 ready:
  preview-mctl-web-3d9478 created 2026-12-17T18:14:32Z
  preview-mctl-web-69de7e created 2026-12-17T18:48:45Z
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
