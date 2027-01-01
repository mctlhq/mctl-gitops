# Tasks: incident-6afd9666

1. [ ] Search mctl-gitops for the "photos" tenant/namespace and its ResourceQuota definition.
2. [ ] If found and PVCs are legitimately used, raise the persistentvolumeclaims count quota minimally; if not found or unjustified, make no change and document why.
3. [ ] Verify the change touches nothing outside the photos quota field and does not modify monitoring-kube-state-metrics.
