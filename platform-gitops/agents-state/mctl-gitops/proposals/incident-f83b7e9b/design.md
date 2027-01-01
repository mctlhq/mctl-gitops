# Design: incident-f83b7e9b

## Diagnosis
KubeQuotaFullyUsed fired because the admins namespace uses 10 of 10 Service
objects under ResourceQuota admins-quota (per mctl-agent's evidence). Other
dimensions have headroom (pods 14/16, limits.memory about 79%). The service label
(monitoring-kube-state-metrics) is only the exporter that reports the quota
metric. The Service count is set by the tenant ResourceQuota, not by a service
values.yaml field, and mctl-agent found no sign that a deploy is blocked.
This is a capacity warning, and the right quota value is a human judgement.
My own log lookup failed (service not found), so nothing contradicts that.

## Proposed Fix
No verified change exists. The implementer should find where admins-quota is
defined in mctl-gitops (grep for "admins-quota" and the services quota). If it is
defined there, and the admins tenant has a legitimate need, a one-field increase
of the services limit from 10 is a possible change, but this cannot be verified
from the available evidence. If the quota is not found in gitops or the need is
not evident, make no change.

## Confidence: LOW

## Scope
Minimal. Only touch the single field or rule that causes this specific alert.
