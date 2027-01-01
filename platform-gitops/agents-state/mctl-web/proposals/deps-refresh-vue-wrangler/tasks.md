# Tasks: deps-refresh-vue-wrangler

- [ ] 1. Bump vue to 3.5.48 — DoD: build green.
- [ ] 2. Bump wrangler (depends on none) — DoD: wrangler deploy --dry-run passes.
- [ ] 3. Smoke test Worker endpoints (depends on 2) — DoD: expected responses.

## Tests
- [ ] T1. CI build and unit tests.
- [ ] T2. Rate-limit behavior unchanged.

## Rollback
Revert the PR and redeploy the previous build or Worker version.
