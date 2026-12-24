# Design: incident-94d0989f

## Confidence: LOW

## Diagnosis
The labs tenant uses 2 of 2 allowed persistentvolumeclaims in ResourceQuota
labs-quota, so KubeQuotaFullyUsed fires. This is a capacity signal, not a
fault; the monitoring-kube-state-metrics service label is only the exporter.
It is not known whether any workload is currently blocked from creating a PVC,
or whether the two PVCs are legitimate. No service logs were available.

## Proposed Fix
Verify first, then pick the minimal option:
1. Look in mctl-gitops for the labs tenant quota definition (search for
   `labs-quota` or the tenant provisioning values for `persistentvolumeclaims`).
   If it is defined there and the cap of 2 is clearly too tight, raise the
   persistentvolumeclaims count by a small amount (for example 2 -> 4).
2. If the quota is not defined in mctl-gitops (it is created by tenant
   provisioning), make no change and record that in the PR description; the
   alternative is to adjust the KubeQuotaFullyUsed alert rule so a PVC-count
   quota at exactly 100% with nothing blocked does not fire at warning level.
Do not delete any PVC.

## Scope
Minimal. Only touch the single quota field or alert rule that causes this alert.
