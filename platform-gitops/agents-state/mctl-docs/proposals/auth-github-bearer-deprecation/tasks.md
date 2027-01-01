# Tasks: auth-github-bearer-deprecation

- [ ] 1. Read docs/security/authentication.md and docs/mcp/connecting.md; apply `proposed-content.md`. — DoD: no page recommends a raw PAT as bearer without a deprecation note; `vitepress build docs` is green.
- [ ] 2. Confirm with author of dc8f2ca the exact meaning of `deny` and `observe` and the error a refused admin sees. — DoD: all TODO markers resolved or removed.
- [ ] 3. Run `npm run dev` and open the pages. — DoD: renders, containers display, links work.
- [ ] 4. Cross-link from docs/mcp/connecting.md and docs/getting-started/index.md. — DoD: links in place.
- [ ] 5. Open a PR against `mctlhq/mctl-docs`, request `@claude review`, merge. — DoD: deployed to docs.mctl.ai.

## Tests
- [ ] T1. `vitepress build docs` with no errors/warnings.
- [ ] T2. All links resolve.
- [ ] T3. Any code snippets hand-checked.

## Rollback
Revert PR; markdown only.
