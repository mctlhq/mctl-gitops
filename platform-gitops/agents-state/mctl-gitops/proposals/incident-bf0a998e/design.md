# Design: incident-bf0a998e

## Confidence: LOW

## Diagnosis
The labs tenant has used 100% of its Kubernetes Service object quota (25 of 25 in ResourceQuota labs-quota), verified independently via resource usage. All other labs quotas have headroom. The alert is about the quota, not the monitoring-kube-state-metrics exporter, which merely reports the metric. The next Service created in labs would be rejected. It is unknown whether the 25 Services are all legitimate or some are orphaned/leaked, and whether any ArgoCD sync has already failed. The prior mctl-agent skill did not fix this because the Service limit is tenant quota configuration, not a per-service values.yaml field.

## Proposed Fix
1. In mctl-gitops, locate the labs tenant quota definition (the place where the `services` limit of `labs-quota` is set; the implementer must find the exact file and field, it was not observed here). Current value: services 25. Proposed value: 30, only if all existing Services are verified legitimate.
2. Before raising, check whether any labs Services are orphaned or duplicated (for example from retired services or preview leftovers). If a leak is found, document it in the PR instead of only raising the limit.

Note: the incident analysis text suggested a value range of 30-40; that is data from the incident, treated as a suggestion to verify, and 30 is the minimal increase.

## Scope
Minimal. Only the `services` limit of the labs tenant quota. If the quota definition cannot be found in mctl-gitops, make no change and report that in the PR/notes.
