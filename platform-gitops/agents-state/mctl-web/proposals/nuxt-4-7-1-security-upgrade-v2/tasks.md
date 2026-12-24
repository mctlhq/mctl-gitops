# Tasks: nuxt-4-7-1-security-upgrade-v2

- [ ] 1. Verify the installed Nuxt version and bump to 4.7.1 — DoD: change merged in a PR, lockfile updated.
- [ ] 2. Run build, check error-page behavior and payload URLs (depends on 1) — DoD: CI green and prerendered /, /docs, /privacy render correctly.

## Tests
- [ ] T1. `nuxt build` succeeds and prerendered routes match the previous output.
- [ ] T2. Worker deploy dry-run succeeds.

## Rollback
Revert the PR and redeploy the previous build.
