# Tasks: backstage-1-58-0-upgrade-plan

- [ ] 1. Confirm community-plugins compatibility after 22 Dec — DoD: compatibility list recorded.
- [ ] 2. Audit config for OAuth client ID `backstage` and awsalb — DoD: none found or fixed.
- [ ] 3. (depends on 1) Run versions:bump to 1.58.0 and fix build — DoD: tsc, lint and build green.
- [ ] 4. (depends on 3) Check custom plugins for Winston usage — DoD: observability plugin logs work.
- [ ] 5. (depends on 3) Review RBAC for location update — DoD: groups hold create+delete as intended.
- [ ] 6. (depends on 3-5) Deploy to admins then labs — DoD: labs memory not higher than baseline.

## Tests
- [ ] T1. Playwright e2e suite passes.
- [ ] T2. Manual: Dex login, scaffolder run, TechDocs view.

## Rollback
Revert the version bump commit and let ArgoCD redeploy the previous image.
