# Upgrade Nuxt to 4.7.1

## Context
Nuxt versions below 4.6.4 are affected by CVE-2026-128071 (route-rule authorization bypass) and CVE-2026-128070 (Vite @fs exposure); 4.7.1 (30 Nov) is current. Found in the 2026-12-05 inbox. Note: the version docs in context/ disagree (4.6.2 vs Nuxt 4.3.1), so the real versions must be confirmed from package.json first.

## User stories
- AS a platform owner I WANT Upgrade Nuxt to 4.7.1 SO THAT the site and Worker pipeline stay free of known vulnerabilities.

## Acceptance criteria (EARS)
- WHEN the change is merged THE SYSTEM SHALL build and deploy successfully with no new warnings treated as errors.
- WHEN `npm audit --omit=dev` is run THE SYSTEM SHALL report no high-severity findings related to this proposal.
- IF the build or prerender of `/`, `/docs`, `/privacy` fails THEN THE SYSTEM SHALL block the deploy.
- WHILE the change is live THE SYSTEM SHALL keep `/api/*` rate limits unchanged.

## Out of scope
- Framework replacement (ADR 0001) and unrelated dependency upgrades.
