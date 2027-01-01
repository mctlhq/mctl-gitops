# Tasks: incident-9366eef6

1. [ ] Identify the failing scrape targets (vmagent targets with state down, or vm_promscrape_scrape_errors_total by job).
2. [ ] If the failing target is labs/agent-worker-pa-preview, make no change here and note that incident-20e31694 and incident-ef3450e9 cover it.
3. [ ] Otherwise fix or remove only the stale ServiceMonitor or PodMonitor in mctl-gitops, and verify the rendered change.
