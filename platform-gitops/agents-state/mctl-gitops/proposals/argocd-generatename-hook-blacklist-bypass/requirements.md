# Verify and mitigate CVE-2026-145491 (Argo CD)

## Context
CVE-2026-145491 (low, CVSS 2.3) allows generateName-only delete hooks to bypass clusterResourceBlacklist in Argo CD through 3.6.4, and may expose secret values in error/diff messages.

## User stories
- AS a platform operator I WANT AppProject cluster resource restrictions enforced SO THAT the GitOps control plane stays secure and reconciling.

## Acceptance criteria (EARS)
- WHEN the change is rolled out THE SYSTEM SHALL reach Healthy/Synced for all ApplicationSet-generated apps in `admins` and `labs`.
- WHILE the rollout is in progress THE SYSTEM SHALL keep existing Applications reconciling without manual intervention.
- IF post-rollout verification fails THEN THE SYSTEM SHALL be rolled back via git revert.
- WHEN the fixed version is running THE SYSTEM SHALL no longer exhibit the vulnerable behavior described.

## Out of scope
- Major version upgrades, migrating away from ArgoCD, new components.
