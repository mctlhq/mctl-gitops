# Tasks: custom-domains-role-requirements

- [ ] 1. Apply `proposed-content.md` to `docs/guides/domains.md` and `docs/security/authorization.md`. - DoD: files updated, `vitepress build docs` green.
- [ ] 2. Confirm portal 4.32.2+ is in production and resolve the TODO on the refusal message. - DoD: unverified tag removed, TODO resolved.
- [ ] 3. Run `npm run dev` and open both pages. - DoD: tables render, links work.
- [ ] 4. Cross-link domains.md <-> authorization.md. - DoD: in place.
- [ ] 5. Open a PR against `mctlhq/mctl-docs`, request `@claude review`, merge. - DoD: deployed to docs.mctl.ai.

## Tests
- [ ] T1. `vitepress build docs` with no errors or warnings.
- [ ] T2. All links resolve.
- [ ] T3. Roles in tables match commit 8e747fe.

## Rollback
Revert PR. Markdown only.
