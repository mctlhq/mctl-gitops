# Tasks: oidc-signing-key-rotation

- [ ] 1. Update `docs/security/authentication.md` with the section from `proposed-content.md`. — DoD: section present, `vitepress build docs` is green.
- [ ] 2. Resolve the JWE config TODO with the author of 91e2665 and confirm the JWKS URL. — DoD: no TODO markers remain.
- [ ] 3. Run `npm run dev` and open the page. — DoD: renders, mermaid renders.
- [ ] 4. Cross-link related pages (e.g. portal in `docs/platform/components.md`) if appropriate. — DoD: links in place.
- [ ] 5. Open a PR against `mctlhq/mctl-docs`, request `@claude review`, merge. — DoD: deployed to docs.mctl.ai.

## Tests
- [ ] T1. `vitepress build docs` clean.
- [ ] T2. Links resolve.
- [ ] T3. Mermaid block parses.

## Rollback
Revert PR. Markdown only.
