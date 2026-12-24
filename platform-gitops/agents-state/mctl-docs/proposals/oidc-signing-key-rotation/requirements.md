# OIDC provider signing key persistence and rotation

version-status: unverified, see commit SHA

## Context
On 2026-12-10, mctl-portal changed its OIDC provider so the signing key is persisted and rotated (mctl-portal:91e2665). ID tokens survive restarts and replicas serve the same JWKS. Keys rotate every 30 days, are published 15 minutes before they are used for signing, and the predecessor is kept for 2 days. Stored keys can optionally be encrypted with JWE.

Integrators who cache JWKS need these numbers. docs.mctl.ai has no OIDC provider content (docs-tree snapshot 2026-04-27); the nearest page is `docs/security/authentication.md`. Production versions are unverified.

## User stories
- AS an integrator (relying party) I WANT to know rotation timing SO THAT I can set my JWKS cache and avoid validation failures.
- AS a platform admin I WANT to know keys persist and can be encrypted at rest SO THAT restarts do not invalidate tokens.

## Acceptance criteria (EARS)
- WHEN a reader opens the authentication page THE SYSTEM SHALL state that signing keys rotate every 30 days.
- WHEN a reader opens the page THE SYSTEM SHALL state that a new key is published in the JWKS 15 minutes before it signs.
- WHEN a reader opens the page THE SYSTEM SHALL state that the predecessor key stays published for 2 days.
- WHEN a reader opens the page THE SYSTEM SHALL state that ID tokens survive restarts and replicas serve the same JWKS.
- IF the reader wants key encryption THEN THE SYSTEM SHALL say optional JWE encryption of stored keys exists and carry `<TODO: confirm with author of 91e2665>` for the config name.
- THE SYSTEM SHALL carry the note "version-status: unverified, see commit SHA".

## Out of scope
- JWKS/discovery URL and client registration docs (not in the commit).
- Key storage backend details.
- Localisation.
