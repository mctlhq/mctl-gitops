# Tasks: incident-beba179d

1. [ ] Find the edge-classification shadow window date and the EdgeClassificationShadowOverdue rule expiry in mctl-gitops (monitoring/alerting config).
2. [ ] Extend both dates by a dated, explicit interval and add a comment referencing task #3280 item 11. Leave the "null" receiver routing unchanged.
3. [ ] Verify the diff only touches those date fields and the rendered rule is valid.
4. [ ] If the config is not in mctl-gitops, make no change and state this in the PR description.
