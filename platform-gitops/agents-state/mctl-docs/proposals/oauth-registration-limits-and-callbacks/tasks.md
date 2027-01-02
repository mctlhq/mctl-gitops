# Tasks: oauth-registration-limits-and-callbacks

- [ ] 1. Apply `proposed-content.md` to `docs/security/authentication.md` and `docs/mcp/connecting.md`. - DoD: both files updated, `vitepress build docs` is green.
- [ ] 2. Resolve every `TODO: confirm with author` (Retry-After, error body, non-ASCII host, follow-up commit behaviour) against mctl-api `docs/federation.md`. - DoD: no TODO markers remain.
- [ ] 3. Run `npm run dev` and open both pages. - DoD: they render, anchors work.
- [ ] 4. Cross-link authentication.md <-> connecting.md. - DoD: links in place.
- [ ] 5. Open a PR against `mctlhq/mctl-docs`, request `@claude review`, merge. - DoD: deployed to docs.mctl.ai.

## Tests
- [ ] T1. `vitepress build docs` with no errors or warnings.
- [ ] T2. All links in changed pages resolve.
- [ ] T3. Verify the 60/hour, 24h and 90-day figures against commit 6931908.

## Rollback
Revert PR. Markdown only, low risk.
