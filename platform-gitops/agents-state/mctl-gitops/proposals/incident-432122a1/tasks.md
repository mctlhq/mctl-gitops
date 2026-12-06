# Tasks: incident-432122a1

1. [ ] Search mctl-gitops for the forgejo-reconcile CronJob definition; if not found, make no change and stop.
2. [ ] If found, inspect image tag, resource limits, deadlines, backoffLimit and secret references; change only a field that is clearly wrong.
3. [ ] Optionally set ttlSecondsAfterFinished / failedJobsHistoryLimit so old failed Jobs are cleaned up.
4. [ ] Verify the change renders correctly and touches nothing else.
