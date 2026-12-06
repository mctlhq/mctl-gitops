# Tasks: mcp-run-history-unread-state

- [ ] 1. Update `docs/mcp/tools-reference.md` with the content from `proposed-content.md`. Resolve every `<TODO: confirm with author ...>` marker first. — DoD: file updated, `vitepress build docs` is green.
- [ ] 2. Update `.vitepress/config.{js,ts}` — not needed (no new page). — DoD: sidebar unchanged and still valid.
- [ ] 3. Run `npm run dev` locally and open the page. — DoD: it renders, links work.
- [ ] 4. Cross-link: link from any agents/troubleshooting page that discusses run history. — DoD: cross-references in place.
- [ ] 5. Open a PR against `mctlhq/mctl-docs`, request a `@claude review`, merge. — DoD: deployed to docs.mctl.ai.

## Tests
- [ ] T1. `vitepress build docs` with no errors and no warnings.
- [ ] T2. Every link in the changed page resolves (no 404s).
- [ ] T3. Code snippets hand-checked.

## Rollback
- Revert PR. Low risk — markdown only.
