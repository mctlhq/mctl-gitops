# Design: nuxt-4-7-1-security-upgrade-v2

## Current state
See context/architecture.md. Versions in context are inconsistent (4.6.2 vs 4.3.1); verify against package.json first.

## Proposed solution
Bump nuxt to ^4.7.1 in package.json, refresh lockfile, rebuild, and review the release notes for behavior changes. Supersedes nuxt-4-6-4-security-upgrade if not yet merged.

## Alternatives
- Do nothing: leaves known risk in place.
- Larger migration bundled together: rejected, higher blast radius.

## Platform impact
- Migrations: none beyond dependency bumps.
- Backward compatibility: patch/minor semver; verify with build and prerender.
- Resource impact: build-time only; no runtime memory change, so no added risk for `labs`.
- Risks and mitigations: regression in prerender output; mitigated by diffing dist/ and rollback below.
