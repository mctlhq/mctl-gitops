# Tasks: web-retired-platform-pages-links

- [ ] 1. Run the audit commands in `proposed-content.md` and record hits. — DoD: list of files/lines.
- [ ] 2. Fix each hit per the rules in `proposed-content.md`. — DoD: no hits remain; `vitepress build docs` is green.
- [ ] 3. Confirm current Contact/setup/privacy URLs with author of d227d56. — DoD: TODOs resolved.
- [ ] 4. Run `npm run dev`; open edited pages. — DoD: render, links work.
- [ ] 5. Open a PR against `mctlhq/mctl-docs`, request `@claude review`, merge. — DoD: deployed to docs.mctl.ai.

## Tests
- [ ] T1. `vitepress build docs` clean.
- [ ] T2. `curl -sI` each changed external link returns 2xx/3xx to a live page.
- [ ] T3. `grep -rn "jb.mctl.ai" docs` returns nothing.

## Rollback
Revert PR; markdown only.
