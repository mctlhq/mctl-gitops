# Tasks: incident-0bd8d38d

1. [ ] Coordinate with proposal incident-afb47525 (same root cause); make a single change to platform-gitops/services/labs/agent-worker-managed-preview/values.yaml.
2. [ ] Verify the credential secret reference is correct; never write secret values.
3. [ ] If the preview worker is intentionally idle, set replicaCount: 0; otherwise flag in the PR that the Vault secret needs operator rotation.
