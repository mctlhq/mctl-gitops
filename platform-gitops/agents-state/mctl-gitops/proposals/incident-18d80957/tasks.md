# Tasks: incident-18d80957

1. [ ] Check whether the fix from proposal incident-d85ec4d4 (watchdog ExternalSecret reference) is already applied; if so, make no further change.
2. [ ] Otherwise read platform-gitops/services/labs/mctl-alice/values.yaml and the ExternalSecret labs-mctl-alice-watchdog template; correct the wrong store/Vault key/property reference.
3. [ ] If the Vault entry is missing, change nothing and describe the operator action in the PR description.
