# Design: incident-2da62c19

## Confidence: LOW

## Diagnosis
The labs tenant is using 2 of 2 allowed PersistentVolumeClaims in ResourceQuota labs-quota (100%). The alert carries the monitoring-kube-state-metrics service label only because that exporter reports the quota metric; it is not the cause, and changing its values.yaml would not help. The quota is full but not exceeded, and no evidence shows a Pending pod or failed PVC creation. mctl-agent's earlier analysis (LOW confidence, fixable=false) reached the same conclusion. It is unknown which labs services own the two PVCs and whether the quota of 2 is intentional.

## Proposed Fix
No automatic change. Do NOT edit monitoring-kube-state-metrics values. Raising the persistentvolumeclaims quota on labs-quota is a capacity decision and falls outside the values.yaml-only scope. Implementer should verify whether a labs workload is blocked on a third PVC (namespace events, Pending pods). If a tenant quota definition exists in mctl-gitops and a workload is demonstrably blocked, raise the PVC count by the smallest amount needed; otherwise make no change and record that in the PR/notes.

## Scope
Minimal. Only the labs-quota persistentvolumeclaims value, and only if a blocked workload is confirmed.
