# Tasks: incident-d5fc9826

1. [ ] Verify whether MctlTelegramSessionBorrowFastBurn is still firing for labs/mctl-telegram; if resolved and no rule defect is found, make no change
2. [ ] Inspect the mctl-telegram SLO burn alert rule and confirm whether a `for:` duration or short-window pairing is missing
3. [ ] Only if step 2 shows flapping near the threshold, make the minimal rule adjustment; otherwise leave unchanged
