# Tasks: incident-1a2cf5cc

1. [ ] Locate the values.yaml for service "authority" of tenant "mctl-streamline-authority" in mctl-gitops; if absent, stop and make no change.
2. [ ] If present, raise resources.limits.cpu by about 50 percent, staying within the tenant quota.
3. [ ] Verify the diff touches only that field and the new limit is not below the CPU request.
