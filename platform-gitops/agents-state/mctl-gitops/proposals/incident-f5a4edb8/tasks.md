# Tasks: incident-f5a4edb8

1. [ ] Locate the values file for tenant photos, service photos-server in mctl-gitops; if absent, make no change and stop.
2. [ ] If present, raise resources.limits.cpu modestly (about +50 percent), leaving requests unchanged.
3. [ ] Verify the diff touches only that field and that the values file still renders.
