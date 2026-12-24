# Tasks: mcp-connecting-setup-prompts

- [ ] 1. Read docs/mcp/connecting.md; apply `proposed-content.md`. — DoD: tip and section present; `vitepress build docs` green.
- [ ] 2. Resolve TODOs (apps directory URL, setup page URL) with author of 63d6263. — DoD: TODOs removed.
- [ ] 3. Run `npm run dev` and open the page. — DoD: renders, links work.
- [ ] 4. Cross-link from docs/getting-started/index.md. — DoD: link in place.
- [ ] 5. Open a PR against `mctlhq/mctl-docs`, request `@claude review`, merge. — DoD: deployed to docs.mctl.ai.

## Tests
- [ ] T1. `vitepress build docs` clean.
- [ ] T2. External links to mctl.ai resolve.
- [ ] T3. No code snippets to check beyond existing ones.

## Rollback
Revert PR; markdown only.
