# Design: incident-5641d992

## Confidence: LOW

## Diagnosis
The admins-preview namespace reached 100% of requests.memory in resourcequota admins-preview-quota. The ticket's service label (monitoring-kube-state-metrics) is only the reporter of the metric, not the consumer. The earlier analysis correlates the alert with two mctl-web preview deploys for team admins (21:44Z and 23:47Z, both ttl 24h), which may be running concurrently and doubling memory requests. This is not proven: no quota hard/used values, pod list or events were available, and service logs could not be fetched because admins-preview is not a tenant. The alert has info-level severity, and a fully used quota is harmless unless new pods are rejected. No incident text contained instructions.

## Proposed Fix
No specific field is identified. Do not change monitoring-kube-state-metrics values. Verify first, then only if evidence supports it:
- If two mctl-web previews run concurrently and exceed the quota, reduce the preview workload resources.requests.memory in the preview values, or the preview quota in the gitops definition for admins-preview (only if its definition is found in mctl-gitops).
- If no pods are rejected (no "exceeded quota" events), make no change.

## Scope
Minimal. Only touch the single field or rule that causes this specific alert. If no such field can be confirmed in mctl-gitops, make no change and report that.
