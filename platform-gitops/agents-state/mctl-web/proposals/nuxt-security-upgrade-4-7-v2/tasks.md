# Tasks: nuxt-security-upgrade-4-7-v2

- [ ] 1. Verify real Nuxt version in package.json — DoD: discrepancy documented.
- [ ] 2. Bump nuxt to 4.7.1 (depends on 1) — DoD: lockfile updated, build green.
- [ ] 3. Diff prerendered pages (depends on 2) — DoD: no unintended changes.
- [ ] 4. Deploy and smoke test (depends on 3) — DoD: pages 200, forms work.

## Tests
- [ ] T1. CI build and prerender pass.
- [ ] T2. npm audit shows none of the listed CVEs.

## Rollback
Revert the PR and redeploy the previous build or Worker version.
