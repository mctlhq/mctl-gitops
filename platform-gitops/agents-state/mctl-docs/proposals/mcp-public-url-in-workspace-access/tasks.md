# Tasks: mcp-public-url-in-workspace-access

- [ ] 1. Grep `docs/mcp/connecting.md` and `docs/getting-started/index.md` for MCP URLs. - DoD: decision recorded (update or drop).
- [ ] 2. If stale, apply `proposed-content.md`. - DoD: files updated, `vitepress build docs` green.
- [ ] 3. Run `npm run dev` and open the pages. - DoD: render, links work.
- [ ] 4. Cross-link connecting.md and getting-started if both quote the URL. - DoD: in place.
- [ ] 5. Open a PR against `mctlhq/mctl-docs`, request `@claude review`, merge. - DoD: deployed to docs.mctl.ai.

## Tests
- [ ] T1. `vitepress build docs` with no errors or warnings.
- [ ] T2. Links resolve.
- [ ] T3. Any config snippet is hand-checked.

## Rollback
Revert PR. Markdown only.
