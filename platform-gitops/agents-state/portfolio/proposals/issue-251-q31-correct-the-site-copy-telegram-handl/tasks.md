# Tasks: issue-251-q31-correct-the-site-copy-telegram-handl

All copy below must be applied character for character as written in
requirements.md. Nothing outside the listed edits changes.

- [ ] 1. `src/i18n/ui.ts`: set `heroEyebrow.ru`, `heroSubline.{en,ru}` and `aboutParagraphs.{en,ru}[2]` to the strings in requirements.md criteria 2-4. Set the Telegram entry of `contactItems.{en,ru}` to `href: 'https://t.me/MashkovD'` with the new texts (criterion 1). Add `statAttribution` and `colophonGloss` (criteria 5 and 10). In `stackChipUntranslated`, replace `'OAuth 2.0'` with `'OAuth 2.1'` and `'OAuth 2.0 PKCE'` with `'OAuth 2.1 PKCE'`. — DoD: the file type-checks; `heroEyebrow.en`, `aboutParagraphs[0..1]`, `capabilityItems`, `contactIntro` and the other contact entries are byte-identical to before.
- [ ] 2. `src/lib/seo.ts`: third `sameAs` entry becomes `'https://t.me/MashkovD'`. `scripts/check-dist.mjs` `HOME_SAME_AS`: same change. — DoD: `grep -r "t.me/dmitriimashkov" src public scripts` returns nothing.
- [ ] 3. Project markdown (`src/content/projects/`): `mctl-api.{en,ru}.md` chip `OAuth 2.1 PKCE`; `mctl-telegram.{en,ru}.md` chip `OAuth 2.1` and the new last highlight; `seerrsense.{en,ru}.md` new submissions line, and in RU `один источник`; `mctl-design.ru.md` new last highlight; `mctl-portal.{en,ru}.md` four highlights in the given order (criteria 6-9). — DoD: `grep -r "OAuth 2.0" src` returns nothing; EN and RU highlight counts are equal for every project.
- [ ] 4. (depends on 1) `src/pages/index.astro` and `src/pages/approach.astro`: add `<p class="stat-attribution"><Lang en={ui.statAttribution.en} ru={ui.statAttribution.ru} /></p>` immediately after each `<p class="stat-caption">`. `src/styles/site.css`: change the selector `.stat-caption` to `.stat-caption, .stat-attribution`. — DoD: the built `/` and `/approach/` each contain exactly one `.stat-attribution` with both language spans; `ProjectCard.astro` is unchanged.
- [ ] 5. (depends on 1) `src/pages/colophon/index.astro`: add `<span class="eyebrow"><Lang en={ui.colophonGloss.en} ru={ui.colophonGloss.ru} /></span>` directly before `<h1>`. — DoD: the `<h1>` still renders `Colophon` / `Колофон`; Nav, Breadcrumb and Footer are unchanged.
- [ ] 6. (depends on 1) `scripts/build-mcp-catalog.mjs`: the colophon `pages[]` entry title becomes `{ en: `${ui.navColophon.en}: ${ui.colophonGloss.en}`, ru: `${ui.navColophon.ru}: ${ui.colophonGloss.ru}` }`. — DoD: the generated catalog has `Colophon: work journal and ADRs` / `Колофон: журнал работы и ADR`; the other page titles are unchanged; `public/llms.txt` is unchanged.
- [ ] 7. (depends on 1-6) Update the tests that pin old values: `test/ui.test.ts`, `test/home.test.ts`, `test/seo.test.ts`, `test/check-dist.test.ts`, `test/links.test.ts` (fixture URL only). — DoD: no test references `t.me/dmitriimashkov`, `OAuth 2.0`, `internal developer platform` or `доставка с AI-агентами` as an expected value.
- [ ] 8. Add `src/content/journal/<implementation-date>-q31-correct-the-site-copy.md`: `service: portfolio`, `issue: https://github.com/mctlhq/portfolio/issues/251`, `proposal_slug: issue-251-q31-correct-the-site-copy-telegram-handl`, `status: in_progress`, `visibility: public`, `indexing: noindex`, a bilingual `title` (`Q31: Correct the site copy` / `Q31: исправление текстов сайта`), the bilingual `decided` from design.md step 8, `issue_opened_at: '2026-12-07T18:26:31Z'`, `interventions: []`, and no `release`, `released_at` or `deployed_at`. — DoD: the content collection loads; it is the only `in_progress` entry; the `decided` text names the Telegram correction and the removal of "internal".
- [ ] 9. (depends on all) Run `npm run build` and `npm test`. — DoD: both pass; the MCP parity tests comparing the tools with the built pages pass unchanged in their logic.

## Tests

- [ ] T1. `test/ui.test.ts`: exact-value assertions for `heroEyebrow.ru` (and `heroEyebrow.en` unchanged), `heroSubline.{en,ru}`, `aboutParagraphs.{en,ru}[2]`, the Telegram `contactItems` entries, `statAttribution`, `colophonGloss`; `stackChipUntranslated` has `OAuth 2.1` and `OAuth 2.1 PKCE` and lacks both 2.0 chips.
- [ ] T2. Source-scan test: no file under `src/` or `public/` contains `t.me/dmitriimashkov`; no file under `src/` contains `OAuth 2.0`.
- [ ] T3. `test/home.test.ts`: exactly one anchor to `https://t.me/MashkovD`; one `.stat-attribution` right after `.stat-caption` in `.stats`, carrying the EN and RU strings; the JSON-LD `sameAs` equals `[linkedin, github, https://t.me/MashkovD]`.
- [ ] T4. `test/approach.test.ts`: one `.stat-attribution` after the stat caption inside the numbers disclosure.
- [ ] T5. `test/colophon.test.ts`: an `.eyebrow` with `work journal and ADRs` / `журнал работы и ADR` precedes the `<h1>`, and the `<h1>` text is `Colophon` / `Колофон`.
- [ ] T6. MCP catalog / tools test: `portfolio_overview` returns the new `role.ru`, `subline` and colophon page title; `portfolio_get_project` for `mctl-portal` returns four highlights per language in order; for `mctl-telegram` and `seerrsense` it returns the new submissions lines; for `mctl-api` the stack contains `OAuth 2.1 PKCE`. Every project in `portfolio_list_projects` has equal EN and RU highlight counts.
- [ ] T7. No-availability check: the built `dist/index.html` contains none of `open to work`, `available for`, `consulting`, `открыт к работе`, `консалтинг`.
- [ ] T8. The existing suites (`mcp-parity`, `check-dist`, `seo`, `llms-txt`, `journal-*`) pass.

## Rollback

This is a content-only change. Revert the merge commit on `main` with a PR,
let release-please cut a new patch release, and the normal release-deploy and
Worker workflows ship the previous copy. If an immediate site rollback is
needed, use `mctl_rollback_service` (team `labs`, service `portfolio`) to the
previous image tag. The Worker is rolled back only through this repository's
release-triggered workflow. No data or schema needs restoring.
