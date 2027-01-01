# Tasks: incident-82800a98

1. [ ] Check whether platform-gitops/services/photos/photos-server/values.yaml exists; if not, stop and make no change.
2. [ ] If it exists, confirm the current resources.limits.cpu and that it fits the photos tenant quota.
3. [ ] Raise resources.limits.cpu by a modest amount (about 50 percent); leave all other fields unchanged.
4. [ ] Verify the diff touches only that one field.
