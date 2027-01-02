# Role requirements for custom domain changes

version-status: unverified, see commit SHA (mctl-portal 4.32.2 release commit f0cfdf9; deployment not confirmed)

## Context
mctl-portal commit 8e747fe (2026-12-30) changed the custom-domains backend: adding and verifying a domain now requires the developer or owner role, and deleting requires owner. Viewers can still read. `docs/guides/domains.md` and the role matrix in `docs/security/authorization.md` likely do not explain this, so viewers will hit refusals without context.

## User stories
- AS a viewer I WANT to know why I cannot add or verify a domain SO THAT I ask the right person.
- AS a tenant owner I WANT to know which roles may change domains SO THAT I assign roles correctly.

## Acceptance criteria (EARS)
- WHEN a reader opens `docs/guides/domains.md` THE SYSTEM SHALL show a permissions table: add and verify need developer or owner, delete needs owner, viewers read only.
- WHEN a reader opens the role matrix in `docs/security/authorization.md` THE SYSTEM SHALL include a custom domains row with the same rules.
- IF a user without the required role attempts a change THEN the guide SHALL say the portal refuses it. <TODO: confirm with author of 8e747fe the exact error/HTTP status>
- WHILE the portal deployment is unconfirmed THE SYSTEM SHALL flag the change as version-status: unverified until 4.32.2 (or later) is confirmed in production.

## Out of scope
- Other portal plugins' permissions.
- Role assignment how-to.
- Localisation.
