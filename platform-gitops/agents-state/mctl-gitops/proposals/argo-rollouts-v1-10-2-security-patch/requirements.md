# Upgrade Argo Rollouts to v1.10.2

## Context
Argo Rollouts v1.10.2 (2026-11-04) fixes CVE-2026-111943 (removes trust in a compromised CA) and updates Go to 1.26.10.

## User stories
- AS a platform operator I WANT the fix rolled out through GitOps SO THAT the platform is not exposed.

## Acceptance criteria (EARS)
- WHEN Argo Rollouts is upgraded to v1.10.2 THE SYSTEM SHALL keep all existing Rollout resources progressing.
- WHEN CRDs change THE SYSTEM SHALL apply them before the controller upgrade.
- WHEN the upgrade completes THE SYSTEM SHALL report controller version v1.10.2.
- WHILE the rollout is in progress THE SYSTEM SHALL keep tenant `labs` memory usage unchanged.
- IF post-upgrade health checks fail THEN THE SYSTEM SHALL revert to the previous version via git revert.

## Out of scope
- Major-version upgrades and unrelated component bumps.
