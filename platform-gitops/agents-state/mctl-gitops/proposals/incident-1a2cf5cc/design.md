# Design: incident-1a2cf5cc

## Confidence: LOW

## Diagnosis
The CPUThrottlingHigh alert fired for service "authority" in tenant "mctl-streamline-authority". The only evidence is the incident's own advisory analysis (CPU limit too low). The tenant and service could not be found through the platform API (logs and service config lookups both returned not found), so nothing could be independently verified. The tenant name may be wrong, the workload may be deployed outside the catalogue, or it may have been retired since the alert fired. The alert is on the human-review-only list, so it was never auto-fixed.

## Proposed Fix
The implementer must verify first. Search mctl-gitops for a values.yaml belonging to service "authority" / tenant "mctl-streamline-authority".
- If it does not exist: make no change and report that the incident is stale or mislabeled.
- If it exists and sets `resources.limits.cpu`: raise that limit by roughly 50 percent (current value -> 1.5x), or remove the CPU limit only if that matches the repo's conventions. Keep the request unchanged unless the new limit would be below it.

## Scope
Minimal. Only touch the single CPU limit field for this service, and only if the service exists in gitops.
