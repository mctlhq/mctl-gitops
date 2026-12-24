# Path-normalization regression tests

## Context
Recent Nuxt CVEs share one class: path variants (%2F, //, case) bypassing route rules. See inbox 2026-12-19. Version records disagree (architecture.md: Nuxt 4.3.1; current-version.md: 4.6.2), so package.json is the source of truth.

## User stories
- AS a platform owner I WANT automated checks for path-confusion variants SO THAT the public site and Worker stay secure and current.

## Acceptance criteria (EARS)
- WHEN CI runs THE SYSTEM SHALL request /, /docs and /privacy with %2F, // and uppercase variants and assert expected status, redirects and security headers.
- WHEN the Worker receives /api/ path variants THE SYSTEM SHALL apply rate limits and routing identically to the canonical path.
- IF any variant returns different headers or content than canonical THEN THE SYSTEM SHALL fail the CI job.

## Out of scope
- Replacing Nuxt, vee-validate or yup (ADR 0001).
- Changes to Worker business logic or secrets.
