# Design: incident-f5a4edb8

## Confidence: LOW

## Diagnosis
The CPUThrottlingHigh alert fired for photos/photos-server, and mctl-agent's advisory analysis suggests the CPU limit is too low. This could not be independently verified: the platform reports that tenant "photos" and service "photos-server" do not exist, so no logs, pod state or current limits were observable. The alert is also on the human-review-only list, so mctl-agent deliberately proposed no fix. The service may have been retired since the alert fired (the incident is about 3.5 hours old), or the alert may come from an external or differently named workload.

## Proposed Fix
Verify first. Look for the values file of photos/photos-server in mctl-gitops (services/photos/photos-server/values.yaml or equivalent).
- If the service does not exist in gitops: make NO change and close the task with a note that the service is gone.
- If it exists: check resources.limits.cpu and compare with resources.requests.cpu. Raise the CPU limit modestly (for example by 50 percent, or remove a very tight limit in favour of a higher one) and keep the request unchanged.

## Scope
Minimal. Only touch the single CPU limit field for this service. Do not change any other tenant, policy, network or secret setting.
