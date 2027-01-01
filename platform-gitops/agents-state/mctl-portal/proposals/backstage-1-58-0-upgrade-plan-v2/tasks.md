# Tasks: backstage-1-58-0-upgrade-plan-v2

- [ ] 1. Record community-plugins compatibility for all plugins in use — DoD: list committed, no blockers (or go/no-go = no-go).
- [ ] 2. Audit config for static OAuth client `backstage` and `awsalb`; rename if found — DoD: none remain.
- [ ] 3. (depends on 1) Bump to 1.58.0 via versions:bump and fix build — DoD: tsc, lint, build green.
- [ ] 4. (depends on 3) Check custom plugins for direct Winston usage — DoD: observability plugin logging works.
- [ ] 5. (depends on 3) Verify RBAC grants location create+delete to intended groups — DoD: location update works for them, denied for others.
- [ ] 6. (depends on 2-5) Deploy to `admins`, then `labs` — DoD: smoke tests pass; `labs` memory <= baseline.

## Tests
- [ ] T1. Playwright e2e suite passes.
- [ ] T2. Manual: Dex login, scaffolder run, TechDocs view, k8s viewer.
- [ ] T3. Auth backend starts cleanly with the final config.

## Rollback
Revert the version-bump commit and let ArgoCD redeploy the previous image; restore the previous OAuth client name if it was changed.
