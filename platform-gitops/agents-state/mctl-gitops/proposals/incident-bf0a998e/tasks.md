# Tasks: incident-bf0a998e

1. [ ] Find the labs tenant ResourceQuota definition in mctl-gitops and its `services` limit (currently 25).
2. [ ] Check for orphaned or duplicate Services in labs; if the 25 are all legitimate, raise the `services` limit to 30.
3. [ ] Verify only the `services` field changed and other quotas are untouched.
