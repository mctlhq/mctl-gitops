# Tasks: api-sync-windows-endpoint

- [ ] 1. Open `docs/api/index.md`, confirm sync-windows is absent, then apply `proposed-content.md`. — DoD: section exists, `vitepress build docs` is green.
- [ ] 2. Resolve the `<TODO>` markers (kind values). — DoD: no TODO left in the page.
- [ ] 3. Run `npm run dev` and open the page. — DoD: renders, anchors work.
- [ ] 4. Cross-link from any deploy / GitOps page that mentions sync or sync windows. — DoD: links in place.
- [ ] 5. Open a PR against `mctlhq/mctl-docs`, request `@claude review`, merge. — DoD: deployed to docs.mctl.ai.

## Tests
- [ ] T1. `vitepress build docs` with no errors and no warnings.
- [ ] T2. All links resolve.
- [ ] T3. Hand-check the curl examples against the spec; the sample JSON parses with `jq .`.

## Rollback
- Revert PR. Markdown only, low risk.
