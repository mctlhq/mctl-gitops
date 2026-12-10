# Design: incident-9902440d

## Confidence: LOW

## Diagnosis
The alert is accurate: the labs ResourceQuota labs-quota has 27 of 27 Services in use. monitoring-kube-state-metrics only exports the metric and is not at fault. The quota was already raised once (26 to 27) and filled again, so the Service count is growing, probably from stale, duplicate or preview/worker Services, though this is not confirmed. No logs were available for the named service. limits.memory (about 88%) is the next constraint. Raising limits is a tenant-level policy decision. No tenant-supplied text in the incident requested any change.

## Proposed Fix
Do not simply raise the limit. Steps, in order:
1. List Services in labs (mctl_list_services team=labs and the labs gitops values) and identify orphaned or duplicate Services, such as leftover preview or managed-worker Services, and remove them through gitops.
2. Only if all 27 are legitimately needed, raise the services count in the labs tenant quota definition under mctl-gitops by a small step and note that limits.memory is near its ceiling.

## Scope
Minimal. Touch only the labs Service quota or the specific stale Service definitions identified; do not change other quota dimensions.
