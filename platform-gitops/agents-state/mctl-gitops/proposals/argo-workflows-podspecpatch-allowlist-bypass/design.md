# Design: argo-workflows-podspecpatch-allowlist-bypass

## Current state
Argo components are managed through App-of-Apps/ApplicationSet (ADR 0001); see context/architecture.md.

## Proposed solution
Confirm the fixed Argo Workflows release within the current 4.1 line, audit WorkflowTemplates for podSpecPatch/ArtifactGC usage, then patch-bump. Interim: restrict who can submit Workflows via RBAC.

## Alternatives
- Do nothing and rely on network/RBAC controls only: leaves the vulnerable code path.
- Jump to a newer minor/major line: larger blast radius, rejected on patch-day.

## Platform impact
- Migrations: none beyond version/tag bump in this repo.
- Backward compatibility: Patch bump within 4.1 only; workflows using podSpecPatch may need adjustment.
- Resource impact: no new components; `labs` memory neutral (verify limits unchanged).
- Risks and mitigations: staged rollout in `admins` first, git revert for rollback.
