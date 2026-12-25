# Design: incident-6afd9666

## Confidence: LOW

## Diagnosis
The KubeQuotaFullyUsed alert reports that the namespace "photos" uses 100% of its persistentvolumeclaims ResourceQuota (PVC count). The alert labels name monitoring-kube-state-metrics only because that pod exports the metric; the service itself is healthy as far as known. mctl-agent's analysis (llm_diagnosis) found LOW confidence and fixable=false. The responder could not independently verify: the tenant "photos" is not found by the platform API (get_tenant, get_resource_usage and get_service_logs all return "tenant not found"). The tenant may have been deleted, renamed, or is not a mctl-managed tenant, so the alert may be stale or a leftover rule/series. Actual PVC count, quota limit and PVC list are unknown. Severity is info and the quota may be full by design.

## Proposed Fix
Verify before changing anything:
1. Search mctl-gitops for a tenant/namespace "photos" (tenant definitions, quota settings, ArgoCD apps).
2. If the tenant no longer exists in gitops: the alert is stale (leftover namespace or ResourceQuota). No values change is needed; at most, remove the leftover namespace/quota resources if they are defined in gitops. Otherwise make no change.
3. If the tenant exists: raise the persistentvolumeclaims count in that tenant's ResourceQuota by a small amount only if the PVCs are legitimately in use; do not change monitoring-kube-state-metrics values.
If neither applies, make no change and note that in the PR description.

## Scope
Minimal. Do not touch monitoring-kube-state-metrics. Touch at most the single persistentvolumeclaims quota field for the photos tenant.
