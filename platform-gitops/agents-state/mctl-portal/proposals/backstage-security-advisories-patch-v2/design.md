# Design: backstage-security-advisories-patch-v2

## Current state
Backstage backend/app in yarn workspaces (`context/architecture.md`); target line 1.57.4.

## Proposed solution
Audit resolved versions with `yarn why` per package, bump via `backstage-cli versions:bump` to 1.57.4 (covers all minimums), and add a CI script that compares resolved versions to a minimum table. Record the verified versions in the PR description. Review elasticsearch/opensearch search config and local techdocs publisher usage.

## Alternatives
- Pin resolutions individually: drifts from Backstage release set.
- Rely on Renovate PRs: no verification gate.

## Platform impact
- Migrations: follow 1.57.x changes (`catalog.location.delete`, case-sensitive OIDC patterns), see `backstage-1-57-upgrade-checks`.
- Resource impact: neutral for `labs`.
- Risks: plugin compatibility; mitigate with e2e run and staged rollout.
