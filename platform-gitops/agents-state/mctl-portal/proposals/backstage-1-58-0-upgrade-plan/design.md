# Design: backstage-1-58-0-upgrade-plan

## Current state
Backstage 1.57.x, see context/architecture.md; Dex SSO, custom observability plugin, scaffolder tied to mctl-gitops.

## Proposed solution
Run `backstage-cli versions:bump --release 1.58.0` on a branch, on or after 22 Dec. Audit config for static OAuth client `backstage`, review Winston-dependent custom logging in the observability plugin, validate the Rspack 2 frontend build and bundle size, and review RBAC for the location update permission pair. Deploy to `admins` first, then `labs`.

## Alternatives
- Stay on 1.57.4: leaves hardening fixes unapplied.
- Upgrade immediately: violates the wait-a-week guidance.

## Platform impact
- Migrations: config rename if needed; no DB changes expected.
- Backward compatibility: plugin API changes handled by the bump.
- Resource impact: build-time changes mostly; check runtime RSS in `labs` (near its memory limit) before and after.
- Risks: custom plugin breakage on Winston removal; mitigated by smoke tests and rollback.
