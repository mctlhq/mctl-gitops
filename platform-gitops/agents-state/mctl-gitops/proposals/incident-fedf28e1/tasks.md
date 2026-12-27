# Tasks: incident-fedf28e1

1. [ ] Check whether the MctlTelegramToolAvailabilitySlowBurn alert has already cleared as the 6h window rolled forward; if so, make no changes.
2. [ ] Confirm in the alert rule source that `reason=invalid_argument` is or is not excluded from the availability SLO; do not edit thresholds.
3. [ ] If invalid_argument errors are counted, note it for the mctl-telegram code owner as a separate issue; make no change in mctl-gitops.
