# Tasks: incident-e72465fa

1. [ ] Find the zitadel-iac CronJob definition in platform-gitops/services/zitadel/ and review its history/deadline/resource settings.
2. [ ] Verify whether the failure is persistent; make no change if the cause cannot be confirmed (low confidence).
3. [ ] If confirmed, change only the single offending field (for example ttlSecondsAfterFinished, activeDeadlineSeconds or a memory limit).
