# Tasks: workers-sdk-v1-pin

- [ ] 1. Audit deploy.yml and package.json for unpinned Cloudflare tooling — DoD: change merged in a PR, lockfile updated.
- [ ] 2. Pin to v1 and run a deploy dry-run (depends on 1) — DoD: CI green and prerendered /, /docs, /privacy render correctly.

## Tests
- [ ] T1. `nuxt build` succeeds and prerendered routes match the previous output.
- [ ] T2. Worker deploy dry-run succeeds.

## Rollback
Revert the PR and redeploy the previous build.
