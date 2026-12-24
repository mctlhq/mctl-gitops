# Tasks: incident-225b2add

1. [ ] Find the admins-preview-quota definition and preview chart memory request defaults in mctl-gitops; record current values.
2. [ ] Decide: lower preview requests.memory, modestly raise the quota, or make no change (alert is informational and previews expire after 48h). Verify before applying.
3. [ ] If a change is made, edit only that single field and confirm the rendered values look correct.
