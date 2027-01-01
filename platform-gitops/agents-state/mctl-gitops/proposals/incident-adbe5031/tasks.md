# Tasks: incident-adbe5031

1. [ ] Find the zitadel-iac CronJob/Job definition in mctl-gitops and review its resources, backoffLimit and schedule.
2. [ ] Verify whether there is evidence of OOMKilled or a config fault; if none, make no change.
3. [ ] Only if OOMKilled is confirmed, raise the memory limit in the zitadel-iac values.yaml.
