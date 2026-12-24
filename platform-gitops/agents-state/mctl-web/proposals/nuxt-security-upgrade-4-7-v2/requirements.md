# Upgrade Nuxt to 4.7.1 (security)

## Context
Nuxt advisories CVE-2026-128071, 128077, 128074, 128075 and 114132 (route rule bypasses, quadratic-regex DoS, error exposure) are fixed in 4.6.4+; 4.7.1 is latest. See inbox 2026-12-19. Version records disagree (architecture.md: Nuxt 4.3.1; current-version.md: 4.6.2), so package.json is the source of truth.

## User stories
- AS a platform owner I WANT Nuxt upgraded to 4.7.1 SO THAT the public site and Worker stay secure and current.

## Acceptance criteria (EARS)
- WHEN the site is built THE SYSTEM SHALL use Nuxt >= 4.7.1.
- WHEN a request path contains %2F, a leading //, or different letter case THE SYSTEM SHALL apply the same route rules as the canonical path.
- IF the build or prerender fails THEN THE SYSTEM SHALL block the deploy.

## Out of scope
- Replacing Nuxt, vee-validate or yup (ADR 0001).
- Changes to Worker business logic or secrets.
