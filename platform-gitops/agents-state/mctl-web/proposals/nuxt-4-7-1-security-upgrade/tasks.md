# Tasks: nuxt-4-7-1-security-upgrade

- [ ] 1. Confirm current versions in package.json and lockfile — DoD: versions recorded in the PR description.
- [ ] 2. Apply the change described in design.md (depends on 1) — DoD: lockfile updated, install clean.
- [ ] 3. Build and prerender (depends on 2) — DoD: `nuxt build` succeeds; `/`, `/docs`, `/privacy` render.
- [ ] 4. Run `npm audit` (depends on 2) — DoD: no related high findings.
- [ ] 5. Update context/current-version.md and add an ADR via the owner process (depends on 3) — DoD: docs consistent.

## Tests
- [ ] T1. Smoke test the three prerendered routes.
- [ ] T2. Worker dry-run deploy (`wrangler deploy --dry-run`) where relevant.

## Rollback
Revert the PR and redeploy the previous lockfile.
