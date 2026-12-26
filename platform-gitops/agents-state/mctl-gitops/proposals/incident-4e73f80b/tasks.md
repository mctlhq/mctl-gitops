# Tasks: incident-4e73f80b

1. [ ] Read platform-gitops/services/labs/mctl-telegram/values.yaml and note the current CPU and memory requests/limits.
2. [ ] Verify whether the pod is actually CPU-throttled or restarting; if no config-level cause is confirmed, make no change and stop.
3. [ ] If throttling is confirmed, raise only the CPU limit modestly, keeping labs quota (limits.cpu 20, limits.memory 16Gi) within bounds.
