# Tasks: incident-3609e9bd

1. [ ] Read the output of a recent failed labs-mctl-telegram-canary Job pod and identify the failing check.
2. [ ] If and only if the login-path probe is the failing check, set CANARY_LOGIN_PATH to "false" on the canary CronJob in platform-gitops/services/labs/mctl-telegram/values.yaml; otherwise make no values change and document the finding (session re-seed or mctl-telegram code fix) in the PR description.
3. [ ] Verify the diff touches only the canary CronJob env and nothing else.
