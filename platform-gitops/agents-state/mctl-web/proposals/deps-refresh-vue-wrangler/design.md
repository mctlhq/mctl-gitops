# Design: deps-refresh-vue-wrangler

## Current state
Nuxt SSR/prerender site plus a separate Cloudflare Worker deployed via deploy.yml (see context/architecture.md).

## Proposed solution
One PR for the Vue bump and a separate PR for Wrangler (separate deploy path via deploy.yml), each with lockfile changes only.

## Alternatives
- Do nothing: leaves known advisories or drift unaddressed.
- Pin and backport patches manually: higher effort, no benefit.

## Platform impact
- Migrations: none expected beyond lockfile changes.
- Backward compatibility: patch/minor bumps; review release notes for behavior changes.
- Resource impact: static site and Worker; no added memory in `labs`.
- Risks: build or prerender regressions; mitigated by CI build, smoke tests and easy revert.
