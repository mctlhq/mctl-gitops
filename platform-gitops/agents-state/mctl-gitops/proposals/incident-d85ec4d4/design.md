# Design: incident-d85ec4d4

## Confidence: LOW

## Diagnosis
The mctl-alice pod is healthy and serving traffic, so this is not a crash, OOM or quota problem. ArgoCD reports the app Synced but Degraded, with the cause attributed to ExternalSecret labs/labs-mctl-alice-watchdog. The most likely root cause is that this ExternalSecret cannot sync (for example the Vault path or keys it references do not exist, or the SecretStore reference is wrong). That would leave the Secret mctl-alice-watchdog missing, so the watchdog never runs in keep-on mode and MctlAliceWatchdogAbsent fires. This is the same root cause as incident 08173656 (app Degraded). The incident text itself requested no changes. The exact ExternalSecret error was not observed; the implementer must verify.

## Proposed Fix
1. Inspect platform-gitops/services/labs/mctl-alice/values.yaml (and the chart template that renders ExternalSecret labs-mctl-alice-watchdog) and find the Vault remoteRef key/properties it reads.
2. Check that those keys are consistent with what Vault holds at the teams/labs/mctl-alice path convention. If the ExternalSecret references a wrong key name, store name or property, correct that single field in gitops.
3. If the cause is a Vault secret that does not exist, do not invent secret values; record in the PR description that an operator must populate the Vault entry, and make no other change.

## Scope
Minimal. Only touch the single ExternalSecret reference field that causes the sync failure. Do not change watchdog mode, image tag or resources.
