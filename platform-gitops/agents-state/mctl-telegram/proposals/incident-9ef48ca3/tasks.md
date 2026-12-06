# Tasks: incident-9ef48ca3

1. [ ] Read docs/runbooks/canary.md and the canary probe code in the mctl-telegram repo; confirm how a no_session result for the canary user is reported.
2. [ ] If no_session is not reported as a distinct reason, add a distinct failure reason/label for it and mention it in the alert annotation or runbook.
3. [ ] Add or update the runbook section: if the canary reports no_session, re-link the canary Telegram account (operator action).
4. [ ] Verify the change is limited to those files and does not modify alert thresholds, secrets or prometheus-pushgateway config.
