# Design: incident-adbe5031

## Confidence: LOW

## Diagnosis
KubeJobFailed fired for Job zitadel/zitadel-iac-29973317, which looks like a CronJob-generated run of zitadel-iac. The service label monitoring-kube-state-metrics is only the exporter that reports the metric, not the failing workload. No failure reason, pod logs or ArgoCD status were obtainable (log tool returned "tenant not found"), so the root cause is unknown. No change to kube-state-metrics values is justified.

## Proposed Fix
No configuration change is proposed on current evidence. The implementer must first verify the cause before changing anything:
- Inspect the failed Job conditions (BackoffLimitExceeded, DeadlineExceeded) and pod last state.
- Only if OOMKilled is confirmed, raise the memory limit of the zitadel-iac workload in its values.yaml.
- If later CronJob runs succeeded, this is a one-off failure and the failed Job object only needs cleanup; make no repo change.

## Scope
Minimal. Only touch the single field or rule that causes this specific alert. If the cause cannot be confirmed from the repository, make no change and record that in the PR or notes.
