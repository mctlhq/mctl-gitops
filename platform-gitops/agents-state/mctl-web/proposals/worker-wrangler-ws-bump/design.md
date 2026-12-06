# Design: worker-wrangler-ws-bump

## Current state
See context/architecture.md. Nuxt SSG frontend plus Cloudflare Worker deployed via Wrangler in this repo's deploy.yml.

## Proposed solution
Bump wrangler to >=4.171.0 and @cloudflare/vite-plugin to 1.72.1, ensure ws resolves to >=8.23.1 (override if needed); review the compat date change. Pin exact versions in package.json, regenerate the lockfile, and verify with build and smoke tests.

## Alternatives
- Wait for the next scheduled upgrade: rejected, known advisories.
- Use npm overrides only: rejected as a long-term fix, acceptable as a stopgap.

## Platform impact
- Migrations: none expected; review release notes for breaking changes.
- Backward compatibility: public routes and API unchanged.
- Resource impact: build-time/CI only; no added memory in `labs`.
- Risks: prerender regressions; mitigated by build and route smoke tests plus easy revert.
