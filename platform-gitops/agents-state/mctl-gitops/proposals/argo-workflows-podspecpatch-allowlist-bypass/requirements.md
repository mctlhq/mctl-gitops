# Mitigate CVE-2026-54526 in Argo Workflows

## Context
CVE-2026-54526 (CVSS 9.9) lets ArtifactGC.PodSpecPatch bypass the Strict/Secure template reference allow-list; it is an incomplete fix of CVE-2026-31892. All builds and deploys run through Argo Workflows here.

## User stories
- AS a platform operator I WANT the PodSpecPatch allow-list bypass closed SO THAT the GitOps control plane stays secure and reconciling.

## Acceptance criteria (EARS)
- WHEN the change is rolled out THE SYSTEM SHALL reach Healthy/Synced for all ApplicationSet-generated apps in `admins` and `labs`.
- WHILE the rollout is in progress THE SYSTEM SHALL keep existing Applications reconciling without manual intervention.
- IF post-rollout verification fails THEN THE SYSTEM SHALL be rolled back via git revert.
- WHEN the fixed version is running THE SYSTEM SHALL no longer exhibit the vulnerable behavior described.

## Out of scope
- Major version upgrades, migrating away from ArgoCD, new components.
