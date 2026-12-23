# Design: incident-9366eef6

## Confidence: LOW

## Diagnosis
The TooManyScrapeErrors alert says vmagent failed to scrape at least one target for 15 minutes. Neither the failing targets nor the error type are known. The monitoring tenant is not visible to the service log API, so no vmagent logs could be read. The audit log shows no change to the monitoring stack near the alert start. Likely causes are a stale ServiceMonitor or PodMonitor, a restarted or removed target, or a NetworkPolicy. A related alert fired at the same moment: TargetDown for labs-agent-worker-pa-preview-base-service (incident 95424b77), whose pods are crash looping. That service is a plausible failing scrape target, which would also explain the sibling TooManyLogs alert.

## Proposed Fix
No values change can be justified from the evidence. Do not edit the victoria-metrics-k8s-stack chart values speculatively. Verify first whether the failing scrape target is labs/agent-worker-pa-preview (crash looping with "pool credential refused"). If so, this alert resolves once that service is fixed and no change is needed here. If the failing targets are something else, find the stale ServiceMonitor or PodMonitor in mctl-gitops and fix or remove only that object.

## Scope
Minimal. Only touch the single field or rule that causes this specific alert, and only after the failing target is confirmed.
