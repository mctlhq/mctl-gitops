# Design: incident-e72465fa

## Confidence: LOW

## Diagnosis
KubeJobFailed fired for Job zitadel/zitadel-iac-29973317 (a CronJob-spawned run, probably Zitadel IaC reconciliation). The incident's service label (monitoring-kube-state-metrics) is only the alert reporter, not the failing workload, so nothing under that service's values should be changed. No job logs, pod status or exit code could be obtained: the log tool reports the zitadel tenant as unknown. mctl-agent's own diagnosis was LOW confidence and not fixable. No recent change to zitadel was seen in the audit log. The root cause is unknown and may be a transient failure.

## Proposed Fix
No values change is justified by the available evidence. The implementer should first verify:
1. Locate the zitadel-iac CronJob definition under platform-gitops/services/zitadel/ (or the zitadel chart values).
2. Check whether later zitadel-iac runs succeeded. If so, this was transient and no change is needed (the stale failed Job only needs deleting; consider setting failedJobsHistoryLimit / ttlSecondsAfterFinished on the CronJob so failed Jobs do not keep the alert firing).
3. If the CronJob lacks ttlSecondsAfterFinished or has a low activeDeadlineSeconds / memory limit, adjust only that single field, and only if the Job's logs confirm it is the cause.

## Scope
Minimal. Only touch the single field or rule that causes this specific alert, and only after verification. Do not modify monitoring-kube-state-metrics.
