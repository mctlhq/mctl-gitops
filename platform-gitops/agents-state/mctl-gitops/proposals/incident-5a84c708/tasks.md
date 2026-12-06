# Tasks: incident-5a84c708

1. [ ] Locate the MctlTelegramOAuthAvailability burn-rate rules in mctl-gitops and read the 5xx selector expression.
2. [ ] Verify whether canary-probe unknown_state rejections can be counted as 5xx; if not, make no change and note that manual investigation is needed.
3. [ ] If confirmed, exclude the canary/rejection path from the error numerator in that rule only.
