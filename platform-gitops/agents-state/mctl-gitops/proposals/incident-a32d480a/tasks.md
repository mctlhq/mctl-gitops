# Tasks: incident-a32d480a

1. [ ] Verify whether MctlTelegramToolAvailabilityFastBurn is still firing for labs/mctl-telegram; if cleared, make no file change.
2. [ ] If still firing, inspect mctl_tool_invocations_total by tool/status/reason and error logs to identify the failing tool; do not change values.yaml without evidence.
3. [ ] If flood waits are confirmed, open an issue against mctl-telegram for per-user concurrency limiting and flood-wait error classification (code change, not gitops).
