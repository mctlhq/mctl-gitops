# Tasks: incident-9292ae69

1. [ ] Find the photos tenant ResourceQuota definition in mctl-gitops and read the persistentvolumeclaims limit.
2. [ ] Verify the limit is too low for the PVCs the photos services declare; if not, make no change.
3. [ ] Only if verified, raise the persistentvolumeclaims limit by a small margin.
