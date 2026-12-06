# Tasks: incident-d85ec4d4

1. [ ] Read platform-gitops/services/labs/mctl-alice/values.yaml and the template for ExternalSecret labs-mctl-alice-watchdog; identify secretStoreRef and remoteRef key/property.
2. [ ] Verify those references are valid (correct store name, correct Vault path and property names); fix the single wrong field if found.
3. [ ] If the Vault entry itself is missing, change nothing and describe the required operator action in the PR description.
4. [ ] Confirm the change touches only the watchdog ExternalSecret reference.
