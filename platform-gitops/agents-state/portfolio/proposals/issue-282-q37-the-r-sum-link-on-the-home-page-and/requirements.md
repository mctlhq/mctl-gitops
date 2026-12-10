# Q37: the résumé link on the home page and in llms.txt

## Context

Issue mctlhq/portfolio#282 (Q37) is the second of three cycles that replace
mctlhq/portfolio#273. The previous cycle, Q36 (mctlhq/portfolio#281, closed
2026-12-09T22:54:54Z, released in 0.1.73), made the build write
`dist/dmitrii-mashkov-resume.pdf` with `scripts/render-resume.mjs`. Nothing
links to that file yet. This cycle adds one download link to it in the
`<section id="contact">` of the home page, and one line for it in
`public/llms.txt` under `## Get in touch`.

This matters because a visitor or an assistant reading `llms.txt` should be
able to find the résumé without guessing its URL. The change has to keep every
existing gate green: the page-weight budget of `dist/index.html`
(under 40960 bytes), EN/RU parity, the internal link check, the header and CSP
checks, the "no script shipped" rule, and the Q36 employer-leak test.

The issue's GitHub `created_at` is `2026-12-09T22:11:05Z`. The journal entry
of this cycle copies it as `issue_opened_at`.

## User stories

- AS a visitor to the home page I WANT a link in the contact section that
  downloads the résumé SO THAT I can get a one-page summary without writing
  to the author first.
- AS a Russian-reading visitor I WANT the link label and its note in Russian
  SO THAT the contact section reads as written in my language, not partly
  translated.
- AS an assistant reading `llms.txt` I WANT the résumé listed under
  `## Get in touch` SO THAT I can point a user at it by its real URL.
- AS the site owner I WANT tests to tie the link path to the file name the
  generator writes SO THAT a future rename of the PDF cannot leave a broken
  link behind.

## Copy (character for character)

| Key | EN | RU |
| --- | --- | --- |
| `resumeLinkLabel` | `Download résumé (PDF)` | `Скачать резюме (PDF)` |
| `resumeLinkNote` | `One page, in English.` | `Одна страница, на английском.` |

The new `public/llms.txt` line, character for character:

```
- [Download résumé (PDF)](https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf): One page, in English.
```

## Acceptance criteria (EARS)

### Strings

- R1. THE SYSTEM SHALL define in `src/i18n/ui.ts` the key `resumeLinkLabel`
  with `en: 'Download résumé (PDF)'` and `ru: 'Скачать резюме (PDF)'`, and the
  key `resumeLinkNote` with `en: 'One page, in English.'` and
  `ru: 'Одна страница, на английском.'`, exactly as in the Copy table.

### Home page link

- R2. WHEN the home page is built THE SYSTEM SHALL render inside
  `<section id="contact">` of `dist/index.html` exactly one `<a>` element whose
  `href` is `/dmitrii-mashkov-resume.pdf` and which carries the `download`
  attribute.
- R3. THE SYSTEM SHALL render the visible text of that link as the pair
  `<span class="l en">Download résumé (PDF)</span><span class="l ru" lang="ru">Скачать резюме (PDF)</span>`
  (via the existing `Lang` component with `ui.resumeLinkLabel`).
- R4. THE SYSTEM SHALL render `resumeLinkNote` after the link, as an
  `.l.en` / `.l.ru` pair
  (`<span class="l en">One page, in English.</span><span class="l ru" lang="ru">Одна страница, на английском.</span>`),
  outside the `<a>` element.
- R5. WHILE JavaScript is disabled THE SYSTEM SHALL keep the link fully
  usable: it is a plain `<a href download>` with no script, event handler or
  `javascript:` URL involved.
- R6. THE SYSTEM SHALL place the link and its note after the existing
  `<ul class="contact-list">` inside `<section id="contact">`, not as an item
  of that list and not before the `contactIntro` paragraph, so that the
  contact list still holds exactly the four `ui.contactItems` rows and the
  first `<p>` of the section is still `contactIntro`.
- R7. THE SYSTEM SHALL change nothing else on the home page: no other
  element, string, class, attribute or style of `src/pages/index.astro` or
  `src/styles/site.css` changes, and no other page gains a link to the PDF.

### llms.txt

- R8. THE SYSTEM SHALL add to `public/llms.txt` exactly one line, directly
  after the line
  `- [Telegram](https://t.me/MashkovD): Dmitrii Mashkov on Telegram — @MashkovD`
  and before the blank line that precedes `## MCP`, equal to
  `- [Download résumé (PDF)](https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf): One page, in English.`
  No other line of `public/llms.txt` changes.
- R9. THE SYSTEM SHALL assert in `test/llms-txt.test.ts` that the file equals
  the new expected copy, and that the new line equals
  `` `- [${ui.resumeLinkLabel.en}](https://dmitriimashkov.com${path}): ${ui.resumeLinkNote.en}` ``
  where `path` is the PDF path derived from the generator, and that it sits
  directly after the Telegram line.

### Tests tie link to generator

- R10. THE SYSTEM SHALL have a test that reads `scripts/render-resume.mjs` as
  text (without importing or running it), extracts the file name passed to the
  `OUT` path, and asserts that `/` plus that file name equals the `href` of the
  home-page link in `src/pages/index.astro` and in the built `dist/index.html`,
  and the path in the `llms.txt` line.
- R11. THE SYSTEM SHALL have tests that cover, on the built home page: the
  single link inside `#contact`, its `download` attribute, the EN and RU
  label pair inside the link, and the EN and RU note pair after it.

### Gates

- R12. WHEN `npm run build` and `node scripts/check-dist.mjs` run THE SYSTEM
  SHALL keep `dist/index.html` under 40960 bytes and keep the EN/RU parity,
  header, CSP and resume-PDF checks passing.
- R13. WHEN `node scripts/check-links.mjs` runs after `npm run build` THE
  SYSTEM SHALL resolve `/dmitrii-mashkov-resume.pdf` to the file
  `dist/dmitrii-mashkov-resume.pdf` and report no broken internal link.
- R14. THE SYSTEM SHALL ship no new script to the browser: no new `<script>`,
  no new `.js` file under `dist/`, and no change to the inline head script or
  its CSP hash.
- R15. THE SYSTEM SHALL keep `test/resume-leak.test.ts` passing: no built HTML
  page, `dist/mcp-catalog.json` or `dist/llms.txt` names an employer, and the
  journal entry of this cycle names no employer.
- R16. THE SYSTEM SHALL keep `test/home-profile.test.ts`, `test/home.test.ts`
  (including the "no digit in the rendered template" check) and
  `test/ui.test.ts` passing.

### Journal

- R17. THE SYSTEM SHALL add one journal entry for this cycle under
  `src/content/journal/` with `status: in_progress`, `visibility: public`,
  `issue: https://github.com/mctlhq/portfolio/issues/282`,
  `proposal_slug: issue-282-q37-the-r-sum-link-on-the-home-page-and`,
  `issue_opened_at: '2026-12-09T22:11:05Z'`, `interventions: []`, and EN and
  RU `title` and `decided` text that names no employer, credential or internal
  hostname. It carries no `release`, `released_at` or `deployed_at`
  (docs/journal.md).

## Out of scope

- Any change to the PDF, its generator `scripts/render-resume.mjs`, or
  `src/data/resume.json`.
- `resume_url` in the MCP server or catalog (Q38).
- A link to the PDF from any other page or from the MCP App view
  (`/mcp-app/`, `/mcp-app/view.html`).
- Any change to `ui.contactItems`, the MCP `portfolio_get_profile` contacts,
  `src/styles/site.css`, `nginx.conf` or the sitemap.
- Any new `npm test` or `build` script wiring beyond what the new tests need.

## Open questions

- Where exactly the link sits in `#contact` is not stated beyond "the contact
  section". This proposal puts it in one new `<p>` after the contact list,
  because putting it in the list would break `test/home-profile.test.ts`,
  which requires the list to equal the four MCP profile contacts, and putting
  it before the intro would break the same test's "first `<p>` is the contact
  note" check.
- The issue says the link "works without JavaScript". This is met by markup
  (a plain anchor) and asserted by tests on the built HTML; a check in a real
  browser with JavaScript disabled is a reviewer step, not an acceptance
  criterion.
