# Tasks: incident-4d3ebcd3

1. [ ] Locate the MctlTelegramConnectorNoFirstCall alert rule in mctl-gitops and read its expr.
2. [ ] If the expr has no minimum-sample guard, add one so a handful of unlinked users does not fire the alert; otherwise make no change.
3. [ ] Verify the edited rule is valid PromQL and no other rule is touched.
