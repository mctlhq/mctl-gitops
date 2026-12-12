# Design: argocd-v3-6-6-helm-schema-patch

## Current state
Argo components are managed through App-of-Apps/ApplicationSet (ADR 0001); see context/architecture.md.

## Proposed solution
Bump Argo CD to v3.6.6 after auditing all charts (base-service and custom) for external $ref in values.schema.json. Fix charts; use skipSchemaValidation only as a documented, temporary exception.

## Alternatives
- Do nothing and rely on network/RBAC controls only: leaves the vulnerable code path.
- Jump to a newer minor/major line: larger blast radius, rejected on patch-day.

## Platform impact
- Migrations: none beyond version/tag bump in this repo.
- Backward compatibility: Charts with external schema refs fail until fixed.
- Resource impact: no new components; `labs` memory neutral (verify limits unchanged).
- Risks and mitigations: staged rollout in `admins` first, git revert for rollback.
