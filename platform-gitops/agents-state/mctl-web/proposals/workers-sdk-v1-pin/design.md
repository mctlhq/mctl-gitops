# Design: workers-sdk-v1-pin

## Current state
See context/architecture.md. Versions in context are inconsistent (4.6.2 vs 4.3.1); verify against package.json first.

## Proposed solution
Pin wrangler and @cloudflare/vite-plugin to exact v1 versions in package.json and deploy.yml; plan v2 migration as a separate proposal.

## Alternatives
- Do nothing: leaves known risk in place.
- Larger migration bundled together: rejected, higher blast radius.

## Platform impact
- Migrations: none beyond dependency bumps.
- Backward compatibility: patch/minor semver; verify with build and prerender.
- Resource impact: build-time only; no runtime memory change, so no added risk for `labs`.
- Risks and mitigations: regression in prerender output; mitigated by diffing dist/ and rollback below.
