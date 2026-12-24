# Design: incident-128ea1a6

## Confidence: LOW

## Diagnosis
KubeQuotaFullyUsed fired because the persistentvolumeclaims ResourceQuota in namespace `photos` is at 100% of its hard limit. The alert is only reported by kube-state-metrics; that service is not the cause and its values.yaml is not the place to fix it. The prior mctl-agent analysis was LOW confidence and not auto-fixable. On independent checking, the platform API reports "tenant not found: photos", so `photos` is not a registered tenant workspace. The namespace may be a leftover from a deleted tenant, or a namespace managed outside the tenant model. Logs, usage and events could not be read, so it is unknown whether any workload is blocked on PVC creation.

## Proposed Fix
Do not guess a quota value. The implementer should verify first:
1. Search mctl-gitops for the `photos` namespace/ResourceQuota definition (grep for `photos` under platform-gitops and tenants config).
2. If the quota is defined in GitOps and the tenant is active, raise the `persistentvolumeclaims` hard limit by a small increment only if the PVC count is legitimate.
3. If no tenant `photos` exists in GitOps (stale namespace left behind), make no quota change; instead note that the alert is for an orphaned namespace and, if the repo has alert-tuning rules for info-level KubeQuotaFullyUsed, consider excluding the namespace there.
4. If nothing is found, make no change and leave the PR description explaining why.

## Scope
Minimal. Only touch the single quota field or alert rule that causes this alert. Do not edit monitoring-kube-state-metrics values.
