# Design: auth-github-bearer-deprecation

version-status: unverified, see commit SHA

## Source commits
- mctl-api:dc8f2ca — fix(auth): refuse raw GitHub tokens for platform admins
- mctl-api:c37fe96 — companion change (same fix series; subject to confirm)

## Current state of documentation
- Existing page: docs/security/authentication.md (per docs-tree). Body not verified; may present GitHub PAT as a normal bearer.
- Possibly also docs/mcp/connecting.md (PAT-as-bearer instructions). Not verified.

## Proposed solution
Update docs/security/authentication.md: add a "GitHub tokens as bearer" section with a warning container and a table of `GITHUB_BEARER_MODE` values. Remove or mark deprecated any instruction that recommends a PAT as bearer. Update docs/mcp/connecting.md only if it recommends a PAT. The implementer must read both pages first; proposed-content.md uses an UPDATE with before/after placeholders. No sidebar change.

## Alternatives
- New standalone page for the deprecation: dropped, it is a short note that belongs next to the auth methods.
- Put only in a changelog: dropped, readers follow the auth page.

## Impact
- No sidebar/nav change; no mermaid.
- Applies to the docs branch that tracks production; mctl-api version unverified.
