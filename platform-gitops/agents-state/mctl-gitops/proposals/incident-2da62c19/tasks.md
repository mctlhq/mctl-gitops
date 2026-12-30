# Tasks: incident-2da62c19

1. [ ] Verify whether any labs workload is blocked on PVC creation (Pending pods, "exceeded quota" events).
2. [ ] If blocked and the labs-quota definition is in mctl-gitops, raise persistentvolumeclaims by the minimum needed; otherwise make no change.
3. [ ] Do not modify monitoring-kube-state-metrics values.
