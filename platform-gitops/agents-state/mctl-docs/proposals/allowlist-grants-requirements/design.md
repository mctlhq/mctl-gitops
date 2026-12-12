# Design: allowlist-grants-requirements

version-status: unverified, see commit SHA

## Source commits
- mctl-api:d28a888 — feat(allowlist): require a separate pull-request token
- mctl-api:43503d2 — feat(allowlist): check provenance and baseline before dispatch

## Current state of documentation
Existing page: `docs/security/authorization.md` has no allowlist content (per docs-tree snapshot 2026-04-27; content not re-read). Audience (operators vs. tenants) needs author clarification.

## Proposed solution
Add a section "Portal allowlist grants" to `docs/security/authorization.md` (UPDATE; see `proposed-content.md`). Limit it to behaviour in the commits. The exact token flag/env name is left as TODO.

## Alternatives
- New standalone page under `docs/platform/`: dropped until the audience is confirmed; a section is cheaper.
- Operator-only README note in mctl-api (already done by d28a888): insufficient for docs.mctl.ai readers.

## Impact
- Sidebar/nav: none.
- Mermaid: one small flowchart.
- Versioning: main; production version unverified.
