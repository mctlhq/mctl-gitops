# Tasks: allowlist-grants-requirements

- [ ] 1. Update `docs/security/authorization.md` with the section from `proposed-content.md`. — DoD: section present, `vitepress build docs` is green.
- [ ] 2. Confirm audience and token setting name with the author of d28a888; resolve TODOs. — DoD: no TODO markers remain.
- [ ] 3. Run `npm run dev` and open the page. — DoD: renders, mermaid renders.
- [ ] 4. Cross-link from related security/platform pages if appropriate. — DoD: links in place.
- [ ] 5. Open a PR against `mctlhq/mctl-docs`, request `@claude review`, merge. — DoD: deployed to docs.mctl.ai.

## Tests
- [ ] T1. `vitepress build docs` clean.
- [ ] T2. Links resolve.
- [ ] T3. Mermaid block parses.

## Rollback
Revert PR. Markdown only.
