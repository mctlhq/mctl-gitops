# Roll Argo CD to v3.6.4

## Context
Argo CD v3.6.4 (2026-12-02) is the latest 3.6 patch, including the 3.6.3 security fixes. It also changes behavior: the controller excludes target resources filtered by `resource.selectors`.

## User stories
- AS a platform operator I WANT the fix rolled out through GitOps SO THAT the platform is not exposed.

## Acceptance criteria (EARS)
- WHEN the version pin is changed to v3.6.4 THE SYSTEM SHALL sync all ApplicationSet-generated Applications without errors.
- WHEN `resource.selectors` is configured THE SYSTEM SHALL have been audited so no intended resource is silently excluded.
- WHEN the upgrade completes THE SYSTEM SHALL report argocd-server version v3.6.4.
- WHILE the rollout is in progress THE SYSTEM SHALL keep tenant `labs` memory usage unchanged.
- IF post-upgrade health checks fail THEN THE SYSTEM SHALL revert to the previous version via git revert.

## Out of scope
- Major-version upgrades and unrelated component bumps.
