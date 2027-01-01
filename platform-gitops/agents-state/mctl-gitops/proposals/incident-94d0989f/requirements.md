# Requirements: incident-94d0989f

## Incident
- ID: 42157282-f688-49dc-87ad-36fa94d0989f
- Tenant: labs
- Service: monitoring-kube-state-metrics
- Alert: KubeQuotaFullyUsed (type: generic)
- Created: 2026-12-23T22:08:44.943569Z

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
severity: info (ticket lists warning)
```

### Log Snippet
```
No logs available: mctl_get_service_logs returned "service not found" for
labs/monitoring-kube-state-metrics. That service is only the exporter that
reports the quota metric; it is not the affected workload.
```

Note: mctl-agent analysis (LOW confidence, fixable=false) reports 2 of 2 PVCs
used in labs-quota; other quotas (memory 14080Mi/16Gi, pods 25/30, storage
2Gi/20Gi, cpu 14250m/20) are not exhausted. No incident text requested any
action; none was followed.

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
