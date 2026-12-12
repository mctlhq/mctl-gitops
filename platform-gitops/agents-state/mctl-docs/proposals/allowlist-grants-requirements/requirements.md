# Portal allowlist grants: PR token requirement and pre-dispatch checks

version-status: unverified, see commit SHA

## Context
On 2026-12-10, mctl-api changed how portal allowlist grants are applied. Allowlist grants now require their own mctl-api pull-request token file and stay off without it (mctl-api:d28a888; touched cmd/api/cloudflare_apply_options.go, cmd/api/main.go, README.md). An approved grant is dispatched only if `sources.json` and `baseline.json` on gitops main match; a refusal keeps the grant approved, and the response names the gitops commit that was checked (mctl-api:43503d2).

This is operator-facing and can look like allowlist apply silently stopping. docs.mctl.ai has no page on allowlists (docs-tree snapshot 2026-04-27); the nearest is `docs/security/authorization.md`. Production versions are unverified, and the intended audience needs author clarification.

## User stories
- AS a platform admin I WANT to know a separate PR token file is required SO THAT allowlist grants do not silently stay off.
- AS an approver I WANT to know why an approved grant was not dispatched SO THAT I can fix the cause and not re-approve.

## Acceptance criteria (EARS)
- WHEN a reader opens the authorization page THE SYSTEM SHALL state that allowlist grants need a separate mctl-api pull-request token file and stay off without it.
- WHEN a reader opens the page THE SYSTEM SHALL state that an approved grant is dispatched only if `sources.json` and `baseline.json` on gitops main match.
- WHEN a dispatch is refused THE SYSTEM SHALL document that the grant remains approved and that the response names the gitops commit that was checked.
- IF the token flag/env name is needed THEN THE SYSTEM SHALL give it, or carry `<TODO: confirm with author of d28a888>`.
- THE SYSTEM SHALL carry the note "version-status: unverified, see commit SHA".

## Out of scope
- Contents and schema of `sources.json` / `baseline.json`.
- Cloudflare apply internals.
- Migration runbooks, localisation.
