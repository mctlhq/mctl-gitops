# Tasks: incident-128ea1a6

1. [ ] Search mctl-gitops for the `photos` namespace, tenant and ResourceQuota definition.
2. [ ] If an active definition exists, verify whether the PVC limit is legitimately exhausted; if so raise `persistentvolumeclaims` by a small increment. Otherwise make no quota change.
3. [ ] If `photos` is an orphaned namespace with no GitOps definition, make no change to quotas and document that in the PR; optionally exclude it from the info-level KubeQuotaFullyUsed rule if such a rule exists in the repo.
4. [ ] Verify the diff touches only the single quota field or alert rule.
