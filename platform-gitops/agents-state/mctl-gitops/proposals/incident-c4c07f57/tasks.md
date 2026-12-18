# Tasks: incident-c4c07f57

1. [ ] Find the definition of ResourceQuota admins-preview-quota in mctl-gitops and read its requests.memory hard value and the mctl-web preview memory request.
2. [ ] If the quota cannot hold two concurrent mctl-web previews, raise requests.memory just enough to fit them; otherwise make no change and note that the preview-deploy workflow owns the fix.
3. [ ] Verify only the single quota field changed and monitoring-kube-state-metrics values are untouched.
