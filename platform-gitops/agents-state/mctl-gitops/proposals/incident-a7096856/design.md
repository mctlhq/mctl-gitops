# Design: incident-a7096856

## Confidence: LOW

## Diagnosis
The labs tenant uses about 15008Mi of its 16Gi (16384Mi) limits.memory quota in ResourceQuota labs-quota (about 91.6%), leaving about 1376Mi of headroom. The alert is attached to monitoring-kube-state-metrics only because it exports the quota metric; it is not the cause. Usage has grown gradually (13952Mi on 2026-12-29, 14464Mi on 2026-12-28 per earlier incidents) with no recent deploys. Nothing is blocked now, but a rollout surge pod could hit the quota. mctl-agent's analysis (LOW confidence, fixable=false) concluded this is a capacity-planning issue.

## Proposed Fix
No automatic change. Do NOT lower monitoring-kube-state-metrics limits (negligible gain, risks destabilizing monitoring). Implementer should verify per-pod limits.memory in labs and whether any ReplicaSet reports FailedCreate with "exceeded quota". If a tenant quota definition exists in mctl-gitops and a rollout is demonstrably blocked, raise limits.memory modestly (for example 16Gi to 20Gi, as suggested by the prior analysis) or right-size the largest labs services; otherwise make no change and record that.

## Scope
Minimal. Only the labs-quota limits.memory value, and only if a blocked rollout is confirmed.
