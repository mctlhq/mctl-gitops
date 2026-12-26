# Execute Backstage 1.58.0 upgrade (post wait-window go/no-go)

## Context
Backstage 1.58.0 (15 Dec) bundles security hardening (URL readers, scaffolder `.git` rejection, TechDocs symlinks, Auth0/Cloudflare cache isolation). The earlier plan `backstage-1-58-0-upgrade-plan` required waiting about a week for community-plugins compatibility; that window has elapsed (today 2026-12-26).

This v2 turns the plan into an executable go/no-go with explicit pre-flight gates for the breaking changes: reserved OAuth client ID `backstage`, the location-update permission pair, and the Rspack 2 frontend build. `labs` is near its memory limit, so any runtime memory increase is a risk.

## User stories
- AS a platform admin I WANT the portal on 1.58.0 SO THAT the October-December hardening fixes are active.
- AS an operator I WANT pre-flight gates SO THAT the auth backend does not fail to start after deploy.

## Acceptance criteria (EARS)
- WHEN the upgrade is started THE SYSTEM SHALL have a recorded community-plugins compatibility check for every plugin in use.
- IF a static OAuth client with ID `backstage` exists in config THEN THE SYSTEM SHALL have it renamed before the 1.58.0 image is deployed.
- WHEN a user updates a catalog location THE SYSTEM SHALL require both `catalog.location.create` and `catalog.location.delete`, and RBAC group mappings SHALL grant both to intended groups.
- WHEN the frontend is built with Rspack 2 THE SYSTEM SHALL pass tsc, lint, build and the Playwright e2e suite.
- WHILE the new version runs in `labs` THE SYSTEM SHALL keep memory usage at or below the pre-upgrade baseline.
- IF any gate fails THEN THE SYSTEM SHALL abort the rollout and keep the previous image.

## Out of scope
- Backstage major-version migrations beyond 1.58.0.
- Playwright and Node.js bumps (tracked separately).
