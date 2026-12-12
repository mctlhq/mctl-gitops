# Tasks: backstage-security-advisories-patch-v2

- [ ] 1. Audit resolved versions of affected packages — DoD: table of current vs minimum versions.
- [ ] 2. Bump Backstage to 1.57.4 where below minimum (depends on 1) — DoD: all packages meet minimums.
- [ ] 3. Add CI minimum-version check (depends on 1) — DoD: CI fails on a regression.
- [ ] 4. Deploy to `admins` (depends on 2, 3) — DoD: scaffolder, techdocs, proxy and kubernetes plugins work.

## Tests
- [ ] T1. Scaffolder onboarding run end to end.
- [ ] T2. Dex login and catalog import.
- [ ] T3. Proxy request outside base path is rejected.

## Rollback
Revert the lockfile/package.json commit and redeploy the previous image.
