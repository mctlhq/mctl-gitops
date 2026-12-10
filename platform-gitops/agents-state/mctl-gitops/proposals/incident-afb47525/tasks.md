# Tasks: incident-afb47525

1. [ ] Open platform-gitops/services/labs/agent-worker-managed-preview/values.yaml and find the env/secret reference used for the agent API credential.
2. [ ] Verify the reference points to an existing secret key; fix the reference if it is wrong. Do not write secret values.
3. [ ] If the reference is correct, make no credential change; if the preview worker is intentionally idle, set replicaCount: 0. Otherwise note in the PR that the Vault secret needs operator rotation.
