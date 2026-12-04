# Tasks: incident-7942deed

1. [ ] Check whether TooManyScrapeErrors still fires for vmagent-monitoring-victoria-metrics-k8s-stack and which jobs are failing.
2. [ ] If failing jobs are the labs agent-worker-managed-preview or the managed pool worker, make no change here; rely on proposal incident-afb47525.
3. [ ] If a stale ServiceMonitor/PodMonitor selector is found, correct only that selector in the monitoring stack values; otherwise no change.
