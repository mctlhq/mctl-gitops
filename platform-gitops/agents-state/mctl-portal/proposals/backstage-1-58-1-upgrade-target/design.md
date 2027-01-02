# Design: backstage-1-58-1-upgrade-target

## Current state
Portal 1.0.1 on Backstage, yarn workspaces (see context/architecture.md). Existing plans `backstage-1-58-0-upgrade-plan-v2` cover pre-flight checks for 1.58.0.

## Proposed solution
Amend the upgrade target to 1.58.1 using `yarn backstage-cli versions:bump --release 1.58.1`. Grep `packages/*` and `plugins/*` for `plugin-api-docs-module-protoc-gen-doc`; if found, remove it or follow the README workaround. Reuse the v2 plan's pre-flight checks. Run build, lint and Playwright e2e before merge.

## Alternatives
- Stay on 1.58.0: misses the patch; rejected.
- Wait for 1.59: delays accumulated hardening fixes; rejected.

## Platform impact
- Migrations: none beyond the 1.58.0 plan.
- Backward compatibility: patch release on the same minor.
- Resource impact: build-time only; no runtime memory change, safe for `labs`.
- Risks: a hidden transitive install of the deprecated package; mitigated by a lockfile check and a clean CI install.
