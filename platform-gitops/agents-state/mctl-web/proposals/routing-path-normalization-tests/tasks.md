# Tasks: routing-path-normalization-tests

- [ ] 1. Define variant matrix — DoD: documented list of paths/variants.
- [ ] 2. Implement site check script (depends on 1) — DoD: runs locally and in CI.
- [ ] 3. Add Worker routing tests (depends on 1) — DoD: tests pass.
- [ ] 4. Wire into CI (depends on 2, 3) — DoD: failing variant blocks deploy.

## Tests
- [ ] T1. Inject a deliberate header difference; CI must fail.
- [ ] T2. Run on pre-upgrade Nuxt to confirm detection.

## Rollback
Revert the PR and redeploy the previous build or Worker version.
