# Tasks: incident-a18005d6

1. [ ] Locate the labs tenant ResourceQuota definition (persistentvolumeclaims = 2) and the KubeQuotaFullyUsed rule in mctl-gitops.
2. [ ] Verify whether the quota is intentional (no Pending pods or PVC quota-exceeded evidence in repo/config); if so, adjust the KubeQuotaFullyUsed rule to not fire for PVC-count quotas at 100%.
3. [ ] If evidence shows a labs workload needs another PVC, raise the labs persistentvolumeclaims quota by the minimum required instead.
4. [ ] Verify the change looks correct and touches only the one rule or quota field.
