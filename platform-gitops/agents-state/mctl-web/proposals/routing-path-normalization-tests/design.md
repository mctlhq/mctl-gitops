# Design: routing-path-normalization-tests

## Current state
Nuxt SSR/prerender site plus a separate Cloudflare Worker deployed via deploy.yml (see context/architecture.md).

## Proposed solution
Add a script run against the built output (or preview server) that iterates a matrix of path variants and compares to canonical responses; add a Worker unit test for /api/* variants. Run in CI before deploy.

## Alternatives
- Do nothing: leaves known advisories or drift unaddressed.
- Pin and backport patches manually: higher effort, no benefit.

## Platform impact
- Migrations: none expected beyond lockfile changes.
- Backward compatibility: patch/minor bumps; review release notes for behavior changes.
- Resource impact: static site and Worker; no added memory in `labs`.
- Risks: build or prerender regressions; mitigated by CI build, smoke tests and easy revert.
