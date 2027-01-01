# Tasks: incident-20e31694

1. [ ] Confirm the target-down alert is caused by the crash loop tracked in incident-ef3450e9.
2. [ ] Make no separate change; apply the fix from incident-ef3450e9 if one is identified.
3. [ ] If the pod is Running and Ready and the target is still down, check the ServiceMonitor port name and selector.
