# Tasks: incident-a7096856

1. [ ] Verify whether any labs rollout is blocked by limits.memory quota (FailedCreate "exceeded quota" events, Pending pods).
2. [ ] If blocked and the labs-quota definition is in mctl-gitops, raise limits.memory modestly or right-size the largest labs services; otherwise make no change.
3. [ ] Do not lower monitoring-kube-state-metrics limits.
