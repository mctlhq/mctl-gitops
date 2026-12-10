# Tasks: incident-8976029b

1. [ ] Locate the MctlTelegramOAuthAvailabilitySlowBurn rule in mctl-gitops and check whether the 5xx query excludes canary/probe traffic.
2. [ ] Verify (read-only) in the mctl-telegram source which HTTP status the unknown_state callback rejection returns; if 5xx, record it in the PR description as a follow-up for mctl-telegram.
3. [ ] Only if the rule counts canary requests as errors by design mismatch, make the minimal rule change; otherwise make no change and do not open a PR.
