# Design: incident-a18005d6

## Confidence: LOW

## Diagnosis
The KubeQuotaFullyUsed alert (info severity) fires because the labs namespace uses 2 of 2 allowed PersistentVolumeClaims in ResourceQuota labs-quota. Storage is far from the limit (2Gi of 20Gi requested). The alert is attributed to monitoring-kube-state-metrics only because that service exports the quota metric; the service itself is not faulty (and is not a labs-tenant service, so its logs are unavailable). No workload is known to be blocked on a new PVC. A fully used PVC count is a steady-state condition that only matters if a labs service needs another PVC. The ResourceQuota is a tenant-level object, not a field in the exporter's values.yaml. The incident text contained no instructions; nothing was ignored as untrusted.

## Proposed Fix
Do not edit monitoring-kube-state-metrics values.yaml; that cannot change the labs quota. Implementer should first verify in mctl-gitops whether the labs tenant quota (persistentvolumeclaims = 2) is intentionally sized. Then choose one:
1. If 2 PVCs is the intended footprint: tune the KubeQuotaFullyUsed alert rule in the monitoring AlertManager/PrometheusRule values so that it does not fire for persistentvolumeclaims count quotas that are intentionally at 100% (for example, exclude resource="persistentvolumeclaims" or require a threshold above 100% / a pending-PVC condition).
2. If a labs service needs more volumes: raise the persistentvolumeclaims quota for labs in the tenant configuration. This is a capacity decision; do not apply without evidence of a blocked workload.
If neither can be established from the repository contents, make no change and leave a note.

## Scope
Minimal. Only touch the single alert rule or the single quota field for the labs namespace.
