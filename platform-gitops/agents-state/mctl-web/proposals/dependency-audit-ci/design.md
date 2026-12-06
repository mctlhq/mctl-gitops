# Design: dependency-audit-ci

## Current state
See context/architecture.md. Nuxt SSG frontend plus Cloudflare Worker deployed via Wrangler in this repo's deploy.yml.

## Proposed solution
Add an npm audit step (fail on high, production deps) to CI and enable Renovate or Dependabot grouped weekly updates, checking overlap with the existing automated-dep-updates proposal. Pin exact versions in package.json, regenerate the lockfile, and verify with build and smoke tests.

## Alternatives
- Wait for the next scheduled upgrade: rejected, known advisories.
- Use npm overrides only: rejected as a long-term fix, acceptable as a stopgap.

## Platform impact
- Migrations: none expected; review release notes for breaking changes.
- Backward compatibility: public routes and API unchanged.
- Resource impact: build-time/CI only; no added memory in `labs`.
- Risks: prerender regressions; mitigated by build and route smoke tests plus easy revert.
