# Design: oidc-signing-key-rotation

version-status: unverified, see commit SHA

## Source commits
- mctl-portal:91e2665 — fix(oidc-provider): persist the signing key and rotate it

## Current state of documentation
Existing page: `docs/security/authentication.md` (content not re-read; per docs-tree it has no OIDC provider key lifecycle material). Treat as UPDATE.

## Proposed solution
Add a "OIDC provider signing keys" section to `docs/security/authentication.md` with a timeline table and a mermaid timeline. See `proposed-content.md`. Config names for JWE are TODO.

## Alternatives
- New page `docs/security/oidc-provider.md`: dropped, the change is small and a section suffices.
- Only a changelog entry: dropped, integrators need a stable reference.

## Impact
- Sidebar/nav: none.
- Mermaid: one timeline diagram.
- Versioning: main; production version unverified.
