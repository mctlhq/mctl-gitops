# Tasks: incident-24511edc

1. [ ] Read platform-gitops/services/labs/agent-worker-managed-preview/values.yaml and the mctl-telegram-preview values; check whether MANAGED_RUNTIME_ENABLED is "false" or the pool was rolled back (recent gitops history).
2. [ ] If the rollback is confirmed, change `replicaCount: 1` to `replicaCount: 0` in that values.yaml and note in the PR that the Vault pool token is stale. If not confirmed, make no values change and open the PR description (or an issue) stating that a human must re-mint the pool token into secret/platform/labs/agent-worker-managed-preview/api and restart the pods.
3. [ ] Verify the diff touches nothing but `replicaCount` and that no secret value appears in the change.
