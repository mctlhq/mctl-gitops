# Tasks: web-markdown-copies-for-agents

- [ ] 1. Apply `proposed-content.md` to `docs/mcp/overview.md`. — DoD: section exists, `vitepress build docs` is green.
- [ ] 2. Verify live behaviour: `curl -sI https://mctl.ai/contact/index.md` and `curl -s https://mctl.ai/llms.txt`; resolve TODOs. — DoD: no TODO left, claims match production.
- [ ] 3. Run `npm run dev` and open the page. — DoD: renders, links work.
- [ ] 4. Cross-link from `docs/reference/faq.md` if suitable. — DoD: link in place or skipped with a reason.
- [ ] 5. Open a PR against `mctlhq/mctl-docs`, request `@claude review`, merge. — DoD: deployed to docs.mctl.ai.

## Tests
- [ ] T1. `vitepress build docs` with no errors and no warnings.
- [ ] T2. External links to mctl.ai resolve (no 404).
- [ ] T3. curl example works as written.

## Rollback
- Revert PR. Markdown only.
