# Design: issue-282-q37-the-r-sum-link-on-the-home-page-and

## Current state

- `scripts/render-resume.mjs` (Q36) runs after `astro build` inside the
  `build` script of `package.json` and writes the PDF to
  `const OUT = path.join(DIST_DIR, 'dmitrii-mashkov-resume.pdf');`. The
  constant is not exported, and importing the module would run the generator,
  so a test must read the file name from its source text.
- `scripts/check-dist.mjs` already has `checkResumePdf()` with
  `const RESUME_PDF = 'dmitrii-mashkov-resume.pdf'`: the PDF must exist, be the
  only `.pdf` under `dist/`, stay within 204800 bytes and not appear in any
  sitemap. The same script enforces `dist/index.html` under 40960 bytes,
  `class="l en"` / `class="l ru"` parity, and that `dist/llms.txt` equals
  `public/llms.txt`.
- `src/pages/index.astro` renders `<section id="contact" tabindex={contactFocusTabIndex}>`
  with an `<h2>` (`contactHeading`), one `<p>` (`contactIntro`) and
  `<ul class="contact-list">` built from `ui.contactItems`. Every string goes
  through `src/i18n/Lang.astro`, which outputs
  `<span class="l en">…</span><span class="l ru" lang="ru">…</span>`.
- `src/i18n/ui.ts` exports `ui = { … } as const`. `test/ui.test.ts` checks
  every key for non-empty `en` / `ru` values and exact values of specific keys.
- `test/home-profile.test.ts` (runs after `astro build`) compares the
  `portfolio_get_profile` MCP result with the built `#contact` section: the
  first `<p>` of the section must equal `contact_note`, and the `<li>` rows of
  `.contact-list` must equal the four profile contacts one to one. A fifth
  `<li>` or a `<p>` before the intro would fail it.
- `test/home.test.ts` reads the template of `index.astro` and asserts no digit
  survives after stripping heading tag names; it also builds a temporary
  `astro build` tree (no `render-resume`) to check `dist/index.html` content.
- `public/llms.txt` has a `## Get in touch` section whose four bullet lines
  are built from `ui.contactItems.en` as `- [label](href): text`, ending with
  the Telegram line, then a blank line and `## MCP`. `test/llms-txt.test.ts`
  holds the full expected copy as `EXPECTED` and checks it byte for byte.
- `scripts/check-links.mjs` resolves every internal `<a href>` in `dist/`
  against files on disk; CI (`.github/workflows/build.yml`) runs it after
  `npm run build`, so the PDF exists by then. `nginx.conf` serves it through
  `location /` with `try_files $uri …`.
- `test/resume-leak.test.ts` (after build) scans every built HTML page,
  `dist/mcp-catalog.json` and `dist/llms.txt` for employer names. Journal
  entries render as HTML pages, so the new entry is covered by it.
- `src/styles/site.css` already styles `#contact p`, so a new paragraph in the
  section needs no CSS change.
- Journal entries in progress use `status: in_progress` (docs/journal.md,
  `src/content.config.ts`).

Deployed state checked:

- `$MCTL_GITOPS_ROOT` / `platform-gitops/services/labs/portfolio/values.yaml`:
  tenant `labs`, image `ghcr.io/mctlhq/portfolio` tag `0.1.73` (the Q36
  release that ships the PDF), hosts `labs-portfolio.mctl.ai` and
  `dmitriimashkov.com`. No change to deployed config is needed.
- `gh issue view 282 -R mctlhq/portfolio`: open, `createdAt`
  `2026-12-09T22:11:05Z`.
- `gh issue view 281 -R mctlhq/portfolio`: closed at `2026-12-09T22:54:54Z`,
  so the precondition of the issue holds.
- mctl MCP tools were not called; the gitops file above was enough for this
  change, which touches no deployed setting.

## Proposed solution

1. `src/i18n/ui.ts`: add two keys next to the contact keys, with a short
   comment naming Q37:

   ```ts
   resumeLinkLabel: { en: 'Download résumé (PDF)', ru: 'Скачать резюме (PDF)' },
   resumeLinkNote: { en: 'One page, in English.', ru: 'Одна страница, на английском.' },
   ```

2. `src/pages/index.astro`: inside `<section id="contact">`, directly after
   `</ul>` of `.contact-list`, add one paragraph:

   ```astro
   <p class="resume-link">
     <a href="/dmitrii-mashkov-resume.pdf" download><Lang en={ui.resumeLinkLabel.en} ru={ui.resumeLinkLabel.ru} /></a>{' '}
     <Lang en={ui.resumeLinkNote.en} ru={ui.resumeLinkNote.ru} />
   </p>
   ```

   The href is a literal in the template; it contains no digit, so the "no
   digit" check holds. The class `resume-link` is only a test hook; no CSS
   rule is added (`#contact p` already styles it). Parity stays balanced: two
   new `.l.en` and two new `.l.ru` spans. The added bytes are about 300, far
   from the 40960 limit; the test checks the limit itself.

3. `public/llms.txt`: insert after the Telegram line
   `- [Download résumé (PDF)](https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf): One page, in English.`
   `check-dist` then sees `dist/llms.txt` equal to it, as before.

4. Tests:
   - `test/llms-txt.test.ts`: update `EXPECTED` with the new line; add a test
     that the line after the Telegram line equals
     `` `- [${ui.resumeLinkLabel.en}](https://dmitriimashkov.com${RESUME_PATH}): ${ui.resumeLinkNote.en}` ``.
     The existing contact-rows test keeps slicing exactly
     `ui.contactItems.en.length` rows, so it still passes.
   - New `test/resume-link.test.ts`, with a helper that reads
     `scripts/render-resume.mjs` as text and extracts the file name with
     `/const OUT = path\.join\(DIST_DIR, '([^']+\.pdf)'\)/`, giving
     `RESUME_PATH = '/' + name`. It asserts: `ui.resumeLinkLabel` and
     `ui.resumeLinkNote` equal the Copy table; `index.astro` source has
     exactly one `href="${RESUME_PATH}"` and it carries `download`; the
     llms line uses `RESUME_PATH`. On the built page (skips when
     `dist/index.html` is absent, as `home-profile.test.ts` does):
     the `#contact` element contains exactly one `<a>` whose `href` equals
     `RESUME_PATH` and that has a `download` attribute; the page holds no
     other `<a>` with that href; the anchor's inner HTML holds the EN and RU
     label spans; the EN and RU note spans follow the anchor; the anchor has
     no `on*` attribute and the page gains no `<script>`; `dist/index.html` is
     under 40960 bytes. It uses `test/support/html.ts` (`element`, `balanced`,
     `langText`) as `home-profile.test.ts` does.
   - Wire it: add `test/resume-link.test.ts` to the post-build list in the
     `build` script of `package.json` (it needs `dist/`, like
     `resume-leak.test.ts`). Its source-only tests also run there.
   - `test/ui.test.ts`: add an exact-value test for the two keys.

5. Journal: add
   `src/content/journal/2026-12-09-q37-the-resume-link-on-the-home-page.md`
   (date of the implementing day may differ; the slug is free), copying the
   shape of the Q36 entry with `status: in_progress`, no release fields,
   `issue_opened_at: '2026-12-09T22:11:05Z'`, `interventions: []`, EN/RU
   `title` ("Q37: The résumé link on the home page and in llms.txt" /
   "Q37: Ссылка на резюме на главной странице и в llms.txt") and EN/RU
   `decided` text that describes the change and names no employer.

## Alternatives

- Add the résumé as a fifth entry of `ui.contactItems`. Dropped: the MCP
  profile and `test/home-profile.test.ts` treat that list as the four contact
  channels, the llms.txt row format would need a relative/absolute href split,
  and the `download` attribute does not fit the shared row template.
- Export the file name from `scripts/render-resume.mjs` and import it into
  the page and tests. Dropped: the generator is out of scope, and importing it
  would run the PDF render as a side effect.
- Build the href from a new `ui.ts` constant. Dropped: `ui.ts` holds
  translated copy; a path is not copy, and the test that ties the href to the
  generator already removes the risk of drift.

## Platform impact

- No migration, no deployed-config change, no new runtime dependency. The
  next release image carries the updated `index.html` and `llms.txt`; the PDF
  already ships since 0.1.73.
- Backward compatible: one added link and one added llms.txt line.
- Size: `dist/index.html` grows by a few hundred bytes; the new test and
  `check-dist` enforce the 40960-byte limit.
- Risk: `test/home-profile.test.ts` breaks if the link is placed in the list
  or before the intro. Mitigation: R6 fixes the position after the list.
- Risk: `test/home.test.ts` temporary build has no PDF. Mitigation: no test
  run on that tree checks links; the link check runs only on the real build.
- Rollback: revert the merge commit and release; nothing stateful is
  involved.
