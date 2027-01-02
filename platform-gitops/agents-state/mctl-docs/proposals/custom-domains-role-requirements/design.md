# Design: custom-domains-role-requirements

## Source commits
- mctl-portal:8e747fe - fix(custom-domains): require a write role to change domains ("add and verify need developer or owner, delete needs owner"; touches `plugins/custom-domains-backend/src/router.ts`)

version-status: unverified, see commit SHA (portal 4.32.2 deployment not confirmed). Sibling clones were unavailable; facts are from the inbox only.

## Current state of documentation
- `docs/guides/domains.md` (exists): likely no role information. Body not re-read.
- `docs/security/authorization.md` (exists): role matrix likely lacks a custom domains row. Format unknown.

## Proposed solution
UPDATE `domains.md` with a "Who can change domains" section; UPDATE `authorization.md` with one matrix row. See `proposed-content.md`. Adapt the row to the existing table's columns.

## Alternatives
- Only authorization.md: dropped, users look in the domains guide first.
- Only domains.md: dropped, the matrix would be inconsistent.

## Impact
- Sidebar/nav: none.
- Mermaid: not needed.
- Versioning: applies to portal >= 4.32.2 once deployment is confirmed.
