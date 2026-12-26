# Tasks: tenants-reserved-names

- [ ] 1. Check `docs/guides/tenants.md` for an existing reserved-names section, then apply `proposed-content.md`. — DoD: section exists, `vitepress build docs` is green.
- [ ] 2. Re-read `reserved_tenant.go` on main and refresh the list if it moved on since 1e87279. — DoD: list matches main.
- [ ] 3. Run `npm run dev` and open the page. — DoD: renders, table is readable.
- [ ] 4. Cross-link from any page about the create-tenant operation or its errors. — DoD: links in place.
- [ ] 5. Open a PR against `mctlhq/mctl-docs`, request `@claude review`, merge. — DoD: deployed to docs.mctl.ai.

## Tests
- [ ] T1. `vitepress build docs` with no errors and no warnings.
- [ ] T2. Links resolve.
- [ ] T3. Every name in the doc exists in the source list.

## Rollback
- Revert PR. Markdown only.
