# Tasks: incident-94d0989f

1. [ ] Search mctl-gitops for the labs-quota definition (persistentvolumeclaims limit).
2. [ ] If defined in gitops, raise the persistentvolumeclaims limit modestly (e.g. 2 -> 4); otherwise make no quota change and document why.
3. [ ] Verify the change touches only that one field and that other quotas are unchanged.
