# Design: incident-82800a98

## Confidence: LOW

## Diagnosis
The CPUThrottlingHigh alert fired for photos/photos-server, and mctl-agent's advisory analysis suggests the container CPU limit is too low. This could not be independently verified: the platform reports that tenant "photos" and service "photos-server" do not exist (logs and service config lookups both returned not found), so no pod state, limits or logs were observed. The alert is also on the human-review-only list, so mctl-agent deliberately did not propose a fix. The incident may be stale, refer to a retired service, or come from a workload not managed through the catalogue.

## Proposed Fix
Verify first. Look for platform-gitops/services/photos/photos-server/values.yaml in mctl-gitops.
- If the file does not exist, make NO change and record in the PR/notes that the incident refers to an unmanaged or retired service.
- If it exists, and only if current resources.limits.cpu is demonstrably the throttling cause, raise resources.limits.cpu modestly (for example by 50 percent, keeping requests unchanged) within the tenant quota.

## Scope
Minimal. Only touch the single CPU limit field for this service. Do not alter any other tenant, policy, secret or alert rule.
