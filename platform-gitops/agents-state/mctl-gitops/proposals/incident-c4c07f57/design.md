# Design: incident-c4c07f57

## Confidence: LOW

## Diagnosis
The alert's service label (monitoring-kube-state-metrics) only names the exporter that reports the metric; it is not the consumer. The admins-preview namespace has requests.memory at 100% of admins-preview-quota. Live state shows two mctl-web previews running at once (3d9478 from 2026-12-17T18:14Z and 69de7e from 18:48Z), which is consistent with a leftover preview from an earlier deploy cycle not being deleted before a new one started, so two previews' memory requests fill the quota. The exact quota hard/used values were not observable (no tenant access to admins-preview), so this is not confirmed. The same alert fired earlier on 2026-12-17 and auto-resolved, so it recurs when previews overlap.

## Proposed Fix
The implementer must first verify, then choose the smallest change:
1. Locate where the admins-preview-quota ResourceQuota (requests.memory) is defined in mctl-gitops (search for "preview-quota" / "requests.memory" in the preview namespace provisioning or platform values). Read the hard value and mctl-web preview memory request.
2. If the quota is smaller than 2x the mctl-web preview memory request, raise requests.memory in that file so two concurrent previews fit.
3. If the quota definition cannot be found in mctl-gitops, make no change and record that the fix belongs in the preview-deploy workflow (stale-preview cleanup or concurrency limit), which is out of scope here.
Do not change monitoring-kube-state-metrics values; it is not the cause.

## Scope
Minimal. Only the single requests.memory value of admins-preview-quota. Nothing else.
