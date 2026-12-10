# Design: incident-18d80957

## Confidence: LOW

## Diagnosis
The mctl-alice pod is Running and ready with 0 restarts and no errors in logs. ArgoCD reports labs-mctl-alice as Synced but Degraded, with the message "Caused by external-secrets.io/ExternalSecret:labs/labs-mctl-alice-watchdog". The Degraded health comes from the watchdog ExternalSecret failing to sync, not from the workload. The generic argocd_sync_failed skill missed it because it looks at the workload and sync result, not child ExternalSecret health. Related to incident 0e9a6e7f (MctlAliceWatchdogAbsent), which shares this root cause; a proposal for it exists as incident-d85ec4d4 and the fix should be applied once. The exact ExternalSecret error was not observed; the implementer must verify.

## Proposed Fix
Same change as proposal incident-d85ec4d4: inspect platform-gitops/services/labs/mctl-alice/values.yaml and the ExternalSecret labs-mctl-alice-watchdog template, correct the wrong store/Vault key/property reference if there is one. If the Vault entry is simply missing, make no gitops change and report that an operator must populate it.

## Scope
Minimal. Only the single ExternalSecret reference field. If incident-d85ec4d4 already produced the fix, this proposal needs no additional change.
