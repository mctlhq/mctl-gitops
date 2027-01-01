# Refresh Vue 3.5.48 and Wrangler/Miniflare

## Context
Vue is behind the latest 3.5.48; Wrangler and Miniflare updated in the workers-sdk releases (17 Dec). See inbox 2026-12-19. Version records disagree (architecture.md: Nuxt 4.3.1; current-version.md: 4.6.2), so package.json is the source of truth.

## User stories
- AS a platform owner I WANT routine dependency refresh bundled with the Nuxt upgrade SO THAT the public site and Worker stay secure and current.

## Acceptance criteria (EARS)
- WHEN dependencies are refreshed THE SYSTEM SHALL use Vue >= 3.5.48 and the latest Wrangler 4.x.
- WHEN the Worker is deployed THE SYSTEM SHALL pass a smoke test of /api/github/login, /api/submit validation and /api/contact validation.
- IF a bump breaks the build or Worker tests THEN THE SYSTEM SHALL keep the previous pinned version.

## Out of scope
- Replacing Nuxt, vee-validate or yup (ADR 0001).
- Changes to Worker business logic or secrets.
