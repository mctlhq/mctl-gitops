# Tasks: vue-3-5-47-dependency-sweep

- [ ] 1. Bump vue to 3.5.47 — DoD: change merged in a PR, lockfile updated.
- [ ] 2. Run build and note version drift in the PR (depends on 1) — DoD: CI green and prerendered /, /docs, /privacy render correctly.

## Tests
- [ ] T1. `nuxt build` succeeds and prerendered routes match the previous output.
- [ ] T2. Worker deploy dry-run succeeds.

## Rollback
Revert the PR and redeploy the previous build.
