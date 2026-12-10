# Glovo sign-in, consent renewal and access-request emails

version-status: unverified, see commit SHA (mcp__mctl__* unavailable)

## Context
Between 2026-11-28 and 2026-11-29, mctl-api (a550584, 831f7a5, 4d3b8bb, 1a9e4e8, a4fe513, 2d67008) and mctl-web (a72dba5, 4954320, b6b93cc) changed the Glovo access flow: Glovo resources require Google sign-in, consent version c2-link-v3 (older consent prompts renewal), unapproved users are told where to request access, withdrawing consent needs confirmation, and approval/refusal/expiry emails link to the access page.

NEEDS AUTHOR CLARIFICATION: the inbox says this may be tenant-specific and it is unknown whether it is public-facing. Commit diffs were not available. This proposal therefore keeps the text generic and marks all unclear behaviour with TODOs. The implementer must not publish until the authors confirm the audience.

## User stories
- AS a user accessing Glovo resources I WANT to know which sign-in method and consent is required SO THAT I am not blocked by unexplained prompts.
- AS a user with an expired or older consent I WANT to know I will be asked to renew SO THAT I can complete renewal.
- AS a user without approval I WANT to know where to request access SO THAT I can get unblocked.

## Acceptance criteria (EARS)
- WHEN a reader opens `docs/security/authentication.md` THE SYSTEM SHALL state that Glovo resources require Google sign-in.
- WHEN a reader looks up the consent step THE SYSTEM SHALL state that consent version c2-link-v3 is required and that an older consent triggers a renewal prompt.
- WHEN a reader is not approved THE SYSTEM SHALL explain that sign-in shows guidance on where to request access.
- WHEN a reader withdraws consent THE SYSTEM SHALL state that a confirmation step is required.
- WHEN a reader receives an approval, refusal or expiry email THE SYSTEM SHALL have documented that it points to the access page.
- IF the audience (public vs tenant-specific) is unconfirmed THEN THE SYSTEM SHALL carry a `<TODO: confirm with author>` marker and the section SHALL NOT be published.

## Out of scope
- Access-page URL and approval workflow internals (unknown).
- Email template wording.
- Non-Glovo authentication providers.
