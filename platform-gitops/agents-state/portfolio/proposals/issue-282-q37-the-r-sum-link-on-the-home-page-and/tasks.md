# Tasks: issue-282-q37-the-r-sum-link-on-the-home-page-and

- [ ] 1. Add `resumeLinkLabel` (`en: 'Download résumé (PDF)'`,
  `ru: 'Скачать резюме (PDF)'`) and `resumeLinkNote`
  (`en: 'One page, in English.'`, `ru: 'Одна страница, на английском.'`) to
  `ui` in `src/i18n/ui.ts`, next to the contact keys, with a comment naming
  Q37 / issue #282. — DoD: values match the Copy table character for
  character; `npm test` passes.
- [ ] 2. (depends on 1) In `src/pages/index.astro`, after `</ul>` of
  `.contact-list` inside `<section id="contact">`, add
  `<p class="resume-link"><a href="/dmitrii-mashkov-resume.pdf" download><Lang en={ui.resumeLinkLabel.en} ru={ui.resumeLinkLabel.ru} /></a>{' '}<Lang en={ui.resumeLinkNote.en} ru={ui.resumeLinkNote.ru} /></p>`.
  Change nothing else in the page or in `src/styles/site.css`. — DoD: the
  built `#contact` holds one such link, the contact list still has four rows,
  and the section's first `<p>` is still `contactIntro`.
- [ ] 3. In `public/llms.txt`, insert directly after the Telegram line the
  line
  `- [Download résumé (PDF)](https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf): One page, in English.`
  — DoD: no other line changes; `dist/llms.txt` equals it after build.
- [ ] 4. (depends on 3) Update `EXPECTED` in `test/llms-txt.test.ts` with the
  new line and add the line-derivation test (T2). — DoD: test passes.
- [ ] 5. (depends on 1, 2, 3) Add `test/resume-link.test.ts` (T1, T3-T6) and
  append it to the post-build `node --test` list in the `build` script of
  `package.json`; add the exact-value test (T7) to `test/ui.test.ts`. Do not
  regenerate `package-lock.json`. — DoD: `npm run build` runs and passes it.
- [ ] 6. Add the journal entry
  `src/content/journal/<YYYY-MM-DD>-q37-the-resume-link-on-the-home-page.md`
  modelled on the Q36 entry: `service: portfolio`,
  `issue: https://github.com/mctlhq/portfolio/issues/282`,
  `proposal_slug: issue-282-q37-the-r-sum-link-on-the-home-page-and`,
  `status: in_progress`, `visibility: public`, `indexing: noindex`, EN/RU
  `title` ("Q37: The résumé link on the home page and in llms.txt" /
  "Q37: Ссылка на резюме на главной странице и в llms.txt"), `seoTitle`,
  EN/RU `decided`, `issue_opened_at: '2026-12-09T22:11:05Z'`,
  `interventions: []`, no `release`, `released_at` or `deployed_at`. It names
  no employer, credential or internal hostname. — DoD: journal tests and
  `test/resume-leak.test.ts` pass.
- [ ] 7. (depends on all) Run `npm run build`, `node scripts/check-dist.mjs`
  and `node scripts/check-links.mjs`. — DoD: all pass; `dist/index.html`
  under 40960 bytes; no new `.js` under `dist/`; CSP hash unchanged.

## Tests

- [ ] T1. Generator tie: read `scripts/render-resume.mjs` as text, extract the
  file name from `path.join(DIST_DIR, '<name>.pdf')`, and assert
  `'/' + name` equals the single `href` with `download` in
  `src/pages/index.astro` and the path in the llms.txt résumé line.
- [ ] T2. `test/llms-txt.test.ts`: file equals the new `EXPECTED`; the line
  after the Telegram line equals
  `` `- [${ui.resumeLinkLabel.en}](https://dmitriimashkov.com${RESUME_PATH}): ${ui.resumeLinkNote.en}` ``.
- [ ] T3. Built page (skip if `dist/index.html` absent): `#contact` contains
  exactly one `<a>` with `href` equal to the generator path, with a
  `download` attribute; no other `<a>` on the page has that href.
- [ ] T4. Built page: the anchor contains
  `<span class="l en">Download résumé (PDF)</span>` and
  `<span class="l ru" lang="ru">Скачать резюме (PDF)</span>`; after the anchor
  come `<span class="l en">One page, in English.</span>` and
  `<span class="l ru" lang="ru">Одна страница, на английском.</span>`.
- [ ] T5. Built page: the anchor has no `on*` attribute and no
  `javascript:` href; the count of `<script` tags in `dist/index.html` is the
  same as before (only the existing inline head script).
- [ ] T6. Built page: `dist/index.html` is under 40960 bytes.
- [ ] T7. `test/ui.test.ts`: `resumeLinkLabel` and `resumeLinkNote` equal the
  Copy table values.
- [ ] T8. Existing gates stay green: `test/home-profile.test.ts`,
  `test/home.test.ts`, `test/resume-leak.test.ts`, `check-dist`,
  `check-links`, `check-headers`, CSP tests.

Reviewer step (not an acceptance criterion): open the home page with
JavaScript disabled and confirm the link downloads the PDF in both language
modes.

## Rollback

Revert the implementation merge commit on `main` through a PR and let
release-please cut a patch release; deploy that release through the normal
`release-deploy` path, or use `mctl_rollback_service` to the previous image
tag (`0.1.73`) for `labs/portfolio`. Nothing stateful changes; the PDF itself
stays as shipped in 0.1.73.
