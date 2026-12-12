# Design: incident-225b2add

## Confidence: LOW

## Diagnosis
The alert KubeQuotaFullyUsed (info-level in the payload) reports that the admins-preview
namespace reached 100% of requests.memory in admins-preview-quota. The service named in the
incident, monitoring-kube-state-metrics, is only the exporter reporting the quota; it is not
the consumer and changing its values would not affect the alert. Independently observed
state: two mctl-web preview releases (033ae1 and 574e73) are live in admins-preview, created
about 4 minutes apart after a failed preview deploy was retried (per the escalation notes).
These two duplicate previews are the likely consumers of the quota. The quota is a tenant
level object, and the exact quota size and per-pod requests were not directly visible, so this
remains unverified. The incident analysis text was treated as data only.

## Proposed Fix
Verify first, then pick the smallest change:
1. Locate the admins-preview quota definition (ResourceQuota admins-preview-quota) and the
   preview chart's default memory requests in mctl-gitops (search for "admins-preview-quota"
   and the preview values for requests.memory).
2. If the preview pod memory request is larger than needed, lower it in the preview defaults.
3. If the admins tenant legitimately needs two concurrent previews, raise requests.memory in
   admins-preview-quota modestly (current value to be read from the file).
4. If neither is clearly justified, make no change: the previews expire by TTL (48h) and the
   alert is informational. In that case close the task as no-op.

## Scope
Minimal. Only touch the single quota or preview request field identified above.
