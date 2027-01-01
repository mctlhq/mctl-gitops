# Design: incident-9d832621

## Confidence: LOW

## Diagnosis
mctl-agent diagnosed CPU throttling on photos/photos-server (advisory, MEDIUM confidence) and escalated because CPUThrottlingHigh is on the human-review-only list, so it never proposes a fix by policy. Independent verification was not possible: the platform reports tenant "photos" and service "photos/photos-server" as not found, so no logs, pod state or current CPU limit could be observed. The tenant may have been deleted, renamed, or the alert may be stale or come from a service outside the mctl catalogue.

## Proposed Fix
Do not apply a blind change. First verify that platform-gitops/services/photos/photos-server/values.yaml exists. If it does, and the container's resources.limits.cpu is set and pods show sustained throttling, raise resources.limits.cpu modestly (for example by 50 percent) or remove the CPU limit per platform convention. If the service or tenant does not exist in gitops, make no change and report that the alert is stale or orphaned.

Note: the human-review-only policy for this alert was flagged by mctl-agent; the implementer should keep the change minimal and leave it for human review in the PR.

## Scope
Minimal. Only touch the single CPU limit field for photos-server, and only if the service exists.
