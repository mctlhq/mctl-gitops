# Design: glovo-access-consent-flow

version-status: unverified, see commit SHA

## Source commits
- mctl-api:a550584, 831f7a5, 4d3b8bb, 1a9e4e8, a4fe513, 2d67008 — Glovo OAuth: Google-only sign-in, consent c2-link-v3 with renewal, guidance for unapproved sign-in, confirmation of consent withdrawal (individual subjects not mapped; inbox groups them)
- mctl-web:a72dba5, 4954320, b6b93cc — Glovo approval, refusal and expiry mails point to the access page; principal-tail label on owner card

## Current state of documentation
- Existing page: `docs/security/authentication.md` (JWT/OAuth per `context/docs-tree.md`). It has no Glovo-specific content. Current text not re-read in this run.

## Proposed solution
Update `docs/security/authentication.md` with a short "Glovo access and consent" section. Keep it generic: requirements (Google sign-in, consent c2-link-v3 with renewal), unapproved-user guidance, withdrawal confirmation, email links. All unclear details are TODOs. No sidebar change.

## Alternatives
- Dedicated page under `docs/guides/`: dropped until the authors confirm the flow is public-facing.
- Skip entirely: dropped, but publication is gated on clarification (see requirements).

## Impact
- No sidebar/nav change; a small mermaid flow could be added once the flow is confirmed (omitted now to avoid inventing steps).
- Versioning: main; unverified in production.
