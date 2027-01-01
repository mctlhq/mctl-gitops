# Design: incident-9292ae69

## Confidence: LOW

## Diagnosis
KubeQuotaFullyUsed fired because the photos namespace ResourceQuota is at 100% of its persistentvolumeclaims count. The service label monitoring-kube-state-metrics is only the exporter. Being at 100% means full, not exceeded; no blocked workload is shown. The alert flaps because the quota sits at its limit. The quota hard limit, used count and PVC list were not available.

## Proposed Fix
Locate the photos tenant ResourceQuota definition in mctl-gitops (tenant provisioning values, not a service values.yaml) and check the persistentvolumeclaims limit against the PVCs actually needed. Options, only if verified:
- Raise the PVC count limit by a small margin if all existing PVCs are in use.
- Otherwise make no change; orphaned PVCs are a cluster cleanup matter, not a repo change.
Do not change kube-state-metrics values.

## Scope
Minimal. Only touch the single field or rule that causes this specific alert. If the quota definition is not found in the repo or the need is unverified, make no change.
