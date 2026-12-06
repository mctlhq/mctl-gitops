# Design: incident-432122a1

## Confidence: LOW

## Diagnosis
The KubeJobFailed alert reports that Job forgejo/forgejo-reconcile-29935830 (likely spawned by a CronJob named forgejo-reconcile) failed. monitoring-kube-state-metrics is only the reporter. No job logs, exit code, or failure reason were available: the forgejo tenant is not known to the platform log API, and mctl-agent's own diagnosis was LOW confidence with fixable=false. The root cause is unknown. It may be a one-off failure.

## Proposed Fix
No concrete change is established. The implementer must verify before applying anything:
1. Locate where the forgejo-reconcile CronJob is defined in mctl-gitops (search for "forgejo-reconcile").
2. If defined there, check whether its image tag, resources (memory limit, OOMKilled), activeDeadlineSeconds, backoffLimit or referenced secrets look wrong, and fix only that single field.
3. If it is not managed in mctl-gitops, or the latest runs of the CronJob succeeded (transient failure), make no change and note that in the PR or close the task as no-op.
4. The failed Job object must be deleted by an operator for the alert to clear; this is not a gitops change. Consider setting failedJobsHistoryLimit / ttlSecondsAfterFinished on the CronJob so stale failed Jobs do not keep alerting, only if the CronJob is gitops-managed.

## Scope
Minimal. Only touch the single field or rule that causes this specific alert, and only if verified.
