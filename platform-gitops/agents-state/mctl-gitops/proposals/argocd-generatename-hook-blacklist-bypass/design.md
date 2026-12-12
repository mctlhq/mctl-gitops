# Design: argocd-generatename-hook-blacklist-bypass

## Current state
Argo components are managed through App-of-Apps/ApplicationSet (ADR 0001); see context/architecture.md.

## Proposed solution
Confirm the fixing release (expected on 3.6.x; roll together with argocd-v3-6-6-helm-schema-patch). Audit AppProjects relying on clusterResourceBlacklist and hooks using generateName.

## Alternatives
- Do nothing and rely on network/RBAC controls only: leaves the vulnerable code path.
- Jump to a newer minor/major line: larger blast radius, rejected on patch-day.

## Platform impact
- Migrations: none beyond version/tag bump in this repo.
- Backward compatibility: None expected; fold into the v3.6.6 rollout.
- Resource impact: no new components; `labs` memory neutral (verify limits unchanged).
- Risks and mitigations: staged rollout in `admins` first, git revert for rollback.
