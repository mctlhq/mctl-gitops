# Tasks: devloop-approvals-guide

- [ ] 1. Create `docs/guides/devloop-approvals.md` from `proposed-content.md`. — DoD: file exists, `vitepress build docs` is green.
- [ ] 2. Update `.vitepress/config.{js,ts}` sidebar (Guides). — DoD: page appears in navigation.
- [ ] 3. Resolve the TODO markers with the authors of 909da92 and a1967d4. — DoD: no TODO markers remain.
- [ ] 4. Run `npm run dev` and open the page. — DoD: renders, links work, mermaid renders.
- [ ] 5. Cross-link from `docs/platform/components.md` (portal) and reconcile with proposals `devloop-decide-page-mfa`, `approve-content-digest`. — DoD: cross-references in place.
- [ ] 6. Open a PR against `mctlhq/mctl-docs`, request `@claude review`, merge. — DoD: deployed to docs.mctl.ai.

## Tests
- [ ] T1. `vitepress build docs` with no errors or warnings.
- [ ] T2. All links resolve.
- [ ] T3. Mermaid diagram renders.

## Rollback
Revert PR. Markdown only, low risk.
