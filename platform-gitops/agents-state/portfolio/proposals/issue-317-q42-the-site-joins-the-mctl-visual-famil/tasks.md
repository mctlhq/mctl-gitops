# Tasks: issue-317-q42-the-site-joins-the-mctl-visual-famil

- [ ] 1. Add Space Grotesk 5.3.1 (300/400/500, latin + latin-ext, pinned tarball SHA-256) to `FAMILIES` in `scripts/vendor-assets.mjs`; run `npm run vendor` — DoD: woff2 files and `LICENSES/space-grotesk.txt` committed, `fonts.<hash>.css`, `src/data/assets.json` and hashed site CSS regenerated, `VENDOR_FORCE_OFFLINE=1 npm run vendor` passes.
- [ ] 2. Palette, `--font-heading` stack (with `--font-display` unchanged) and print overrides in `src/styles/site.css` (depends on 1) — DoD: all issue token values in dark and light, print accent is ink, no `#e25a3c`/`#b83d28`, no animation/transition.
- [ ] 3. Grid, header, hero, section two-column, buttons, links, footer CSS (depends on 2) — DoD: values exactly as in requirements; 930px rule wraps links to a second row; links never `display: none`.
- [ ] 4. `Nav.astro`: name wordmark link via `Lang` `ui.heroName`, remove Home link, `aria-current="page"` on `/` — DoD: `ui.navHome` unchanged in `ui.ts`; all required class names kept.
- [ ] 5. `index.astro`: remove numbers block and unused imports; prune `.stats` CSS only if unused elsewhere — DoD: no `<Stat`, caption or attribution in the file; `dist/index.html` has no `class="stats"`; `/approach/`, `/work/`, `/mcp-app/`, MCP numbers unchanged; `ui` strings in use kept.
- [ ] 6. Update `public/og.svg` (depends on 2) — DoD: colours `#111316`/`#f6f5f2`/`#b8bcc3`; `npm run build` renders `dist/og.png` from it; nothing under `dist/` is committed.
- [ ] 7. Rework `scripts/check-contrast.mjs` to read `site.css` overrides (depends on 2) — DoD: 4.5:1 text, 3:1 focus ring in dark, light, print; no dependency on vendored terracotta tokens; `docs/accessibility-checklist.md` figures updated.
- [ ] 8. Update pinning tests: `header`, `nav`, `home`, `a11y`, `link-cascade`, `fonts`, `check-contrast` and any other failing (depends on 2-7) — DoD: tests assert new values.
- [ ] 9. Add ADR `0011-mctl-visual-family.md` and this cycle's journal entry — DoD: ADR in Nygard form with Drivers and Revisit criteria covering the three decisions; `test/adr.test.ts` and journal tests pass.
- [ ] 10. Final verification (depends on all) — DoD: `npm test`, `npm run check`, `npm run build` pass; `git diff --stat` shows nothing under `.github/`, no new runtime dependency, `package-lock.json` untouched or regenerated only with `--package-lock-only`.

## Tests
- [ ] T1. No terracotta in `site.css` and `og.svg`; `--accent` family resolves to the ink values in both themes.
- [ ] T2. Header: name link to `/` with `heroName` EN/RU, then Work, Approach, Colophon, no Home; `aria-current="page"` on `/`.
- [ ] T3. `site.css` has the 930px rule and no rule hiding `.site-nav a`.
- [ ] T4. Home has no stats block; other pages' numbers unchanged.
- [ ] T5. Space Grotesk files, licence and `assets.json` entries present; `--font-heading` stack correct and used by headings; `--font-display` still starts with Onest, so body text is not Space Grotesk.
- [ ] T6. Contrast script passes and is fed by the site.css overrides (mutation: changing an override fails it).
- [ ] T7. No `animation`/`transition` in `site.css`; `dist/` has only `mcp-app/host.js`; CSP and inline script unchanged.

## Rollback
Revert the merge commit and release; no data or infrastructure state is touched. If Space Grotesk vendoring fails the digest check, do not re-pin reflexively; stop and report.
