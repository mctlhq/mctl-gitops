# Requirements: incident-a18005d6

## Incident
- ID: 07cd673a-b064-4c3d-b7f9-b981a18005d6
- Tenant: labs
- Service: monitoring-kube-state-metrics
- Alert: KubeQuotaFullyUsed (type: generic)
- Created: 2026-12-25T10:38:45Z

### Summary
```
Namespace quota is fully used.
```

## Evidence
### Labels
```
alertgroup: kubernetes-resources
namespace: labs
resourcequota: labs-quota
resource: persistentvolumeclaims
service: monitoring-kube-state-metrics
severity: info
```

### Log Snippet
```
No logs available: mctl_get_service_logs returned "service not found:
monitoring-kube-state-metrics (workspace labs)". The service is a platform
monitoring exporter, not a labs-tenant service. The prior mctl-agent analysis
(llm_diagnosis, LOW confidence, fixable=false) reported: persistentvolumeclaims
quota 2/2 used, requests.storage 2Gi of 20Gi, no deploys near alert time.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
