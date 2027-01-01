# Design: nuxt-security-upgrade-4-7-v2

## Current state
Nuxt SSR/prerender site plus a separate Cloudflare Worker deployed via deploy.yml (see context/architecture.md).

## Proposed solution
Bump nuxt to 4.7.1 in package.json and lockfile, rebuild, prerender / , /docs, /privacy and diff output. Review 4.4-4.7 release notes for breaking changes. Update context docs (via a human, since context/ is read-only to the agent).

## Alternatives
- Do nothing: leaves known advisories or drift unaddressed.
- Pin and backport patches manually: higher effort, no benefit.

## Platform impact
- Migrations: none expected beyond lockfile changes.
- Backward compatibility: patch/minor bumps; review release notes for behavior changes.
- Resource impact: static site and Worker; no added memory in `labs`.
- Risks: build or prerender regressions; mitigated by CI build, smoke tests and easy revert.
