# Tasks: backstage-security-advisories-patch

- [ ] 1. Record the currently installed versions of affected packages — DoD: versions noted in the PR description.
- [ ] 2. Apply the change described in design.md (depends on 1) — DoD: yarn install, tsc and build pass.
- [ ] 3. Run lint and Playwright e2e (depends on 2) — DoD: CI green.
- [ ] 4. Deploy via mctl-gitops to `admins` and smoke-test (depends on 3) — DoD: catalog, scaffolder, kubernetes and observability pages load.

## Tests
- [ ] T1. Acceptance criteria above each verified manually or by e2e.
- [ ] T2. yarn why / audit shows no vulnerable versions remaining (where applicable).

## Rollback
Revert the PR in mctl-gitops and let ArgoCD resync the previous image.
