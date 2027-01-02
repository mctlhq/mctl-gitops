# Audit GPG verification settings for the v3.6.7 ARGOCD_GPG_ENABLED fix

## Context
v3.6.7 fixes ARGOCD_GPG_ENABLED=false so that it no longer skips only the first source integrity check, which can change sync outcomes. Tenant `labs` is memory-constrained; this proposal adds no workload to it.

## User stories
- AS a platform operator I WANT an inventory of GPG and signature verification settings in AppProjects and Argo CD config before the 3.6.7 rollout SO THAT platform credentials and sync behavior stay safe.

## Acceptance criteria (EARS)
- WHEN the audit runs THE SYSTEM SHALL report the deployed Argo CD version and whether it contains the fix.
- WHEN a finding is detected THE SYSTEM SHALL record it with the affected path under `platform-gitops/`.
- IF the deployed version lacks the fix THEN THE SYSTEM SHALL schedule the bump to v3.6.7 or later through the existing upgrade proposals.
- WHILE the change is rolled out THE SYSTEM SHALL keep ApplicationSet-generated Applications syncing (ADR 0001).

## Out of scope
- Argo CD major upgrades, migration to Flux, and edits to `agents-state/`.
