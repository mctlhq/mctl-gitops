# Tasks: incident-3ddc744e

1. [ ] Open platform-gitops/services/labs/agent-worker-managed-preview/values.yaml and locate how the worker credential is referenced (env / secret / ExternalSecret).
2. [ ] Verify the referenced key name and Vault path are consistent with the service and the labs-mctl-telegram-preview worker registration. Fix only a wrong reference if found.
3. [ ] If the reference is correct, make no values change and state in the PR description that the credential must be re-issued by an operator. Do not commit secret values.
