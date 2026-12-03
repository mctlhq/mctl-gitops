# Tasks: incident-f8c87f97

1. [ ] Locate the MctlTelegramOAuthAvailabilitySlowBurn rule in mctl-gitops and read the 5xx selector expression.
2. [ ] Verify whether canary-probe unknown_state rejections can be counted as 5xx; if not, make no change and note that manual investigation is needed.
3. [ ] If confirmed, exclude the canary/rejection path from the error numerator, reusing the change from incident-5a84c708 if already applied.
