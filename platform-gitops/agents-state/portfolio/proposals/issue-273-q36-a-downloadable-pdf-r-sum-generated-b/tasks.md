# Tasks: issue-273-q36-a-downloadable-pdf-r-sum-generated-b

- [ ] 1. Record the current release's MCP surface before touching it: on the
  unchanged tree run `node scripts/record-mcp-fixtures.mjs --current`
  (after `npm run catalog`), committing
  `test/fixtures/mcp-<package.json version>/{tools-list,catalog,tools-call}.json`
  as its own commit. — DoD: the new fixture directory exists and
  `node --test test/mcp-compat.test.ts test/mcp-fixtures.test.ts` passes on
  that commit.
- [ ] 2. Add `src/data/resume.json` with exactly the content in design.md
  section 1 (U+2013 and U+2014 as shown). — DoD: the file parses, and its
  strings equal requirements R9 character for character.
- [ ] 3. Add `resumeLinkLabel` and `resumeLinkNote` to `src/i18n/ui.ts`
  (EN `Download résumé (PDF)` / RU `Скачать резюме (PDF)`; EN
  `One page, in English.` / RU `Одна страница, на английском.`). — DoD:
  `test/ui.test.ts` parity passes.
- [ ] 4. Write `scripts/build-resume-pdf.mjs` per design.md section 2: Node
  built-ins only; TTF reader; two simple TrueType WinAnsi fonts embedding
  `scripts/fonts/onest-latin-{400,700}-normal.ttf` as FlateDecode
  `/FontFile2`; A4 layout in the R6 order with one `Tj` per drawn line;
  greedy space-only wrapping; throws on overflow (R3), on an unencodable or
  glyph-less character (R5) and on more than 204800 bytes; Info `/Title` and
  `/Author` `Dmitrii Mashkov`, no `/CreationDate`; optional `/URI` link
  annotations on the four contact lines; writes
  `dist/dmitrii-mashkov-resume.pdf`. (depends on 2, 3) — DoD: running it after
  `astro build` writes a one-page PDF that opens and whose text is selectable;
  two runs produce identical bytes; a temporary extra paragraph makes it exit
  non-zero with the overflow message.
- [ ] 5. Wire the generator into `package.json` `build`:
  `astro build && node scripts/render-og.mjs && node scripts/build-resume-pdf.mjs && node --test test/approach-platform.test.ts test/home-profile.test.ts test/resume-pdf.test.ts test/resume-leak.test.ts`;
  add `test/resume-data.test.ts` to `npm test`. Add no dependency; do not run
  a plain `npm install` (the lockfile does not change). (depends on 4) — DoD:
  `npm run build` produces the PDF; `package-lock.json` is unchanged.
- [ ] 6. Add the link to `#contact` in `src/pages/index.astro` after the
  `contact-list` (`href="/dmitrii-mashkov-resume.pdf"`, `download`, label
  `resumeLinkLabel`, then `resumeLinkNote`, both `<Lang>` pairs). No other
  home page change, no script. (depends on 3) — DoD: `dist/index.html`
  contains the anchor with `download`, both language pairs, stays under
  40960 bytes, and `l en`/`l ru` counts stay equal.
- [ ] 7. Add the résumé row to `public/llms.txt` under `## Get in touch`,
  after the Telegram row:
  `- [Download résumé (PDF)](https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf): One page, in English.`
  and assert it in `test/llms-txt.test.ts`. (depends on 3) — DoD: llms test
  passes; `dist/llms.txt` equals `public/llms.txt`.
- [ ] 8. MCP `resume_url` (depends on 1): `scripts/build-mcp-catalog.mjs`
  sets `profile.resume_url` to the absolute URL (reading only `file` from
  `resume.json`, or a shared constant); `worker/tools.mjs`
  `portfolio_get_profile.run` returns `resume_url`; `scripts/mcp-tool-schemas.mjs`
  adds `resume_url: z.string()` to its output schema;
  `test/mcp-profile.test.ts` expects the new key and value. — DoD: the tool
  returns `resume_url` for `lang` undefined/`en`/`ru` and nothing else new.
- [ ] 9. Align `test/mcp-compat.test.ts` with ADR-0007's "may add output
  properties": strip `additionalProperties: false` from a deep clone of each
  fixture `outputSchema` before validating; add synthetic cases proving an
  added output property passes and a removed or retyped one still fails.
  (depends on 8) — DoD: `test/mcp-compat.test.ts` passes against all
  fixtures including the one from task 1.
- [ ] 10. Extend `scripts/check-dist.mjs` with `checkPdfFiles()` (exactly one
  `.pdf`, the résumé; present; starts with `%PDF-`; at most 204800 bytes), an
  assertion that no sitemap `<loc>` ends in `.pdf`, and that no
  `X-Robots-Tag` appears in `nginx.conf` or `security-headers*.conf`; update
  the header comment and OK line; add cases to `test/check-dist.test.ts`.
  (depends on 5) — DoD: `node scripts/check-dist.mjs` passes on a real
  build and fails on each synthetic bad case.
- [ ] 11. Add the journal entry for this cycle under `src/content/journal/`
  in the existing frontmatter format, `visibility: public`, with EN and RU
  text that names no employer and lists no résumé fact. No ADR (no
  dependency added). — DoD: journal tests pass; the leak test passes.

## Tests

- [ ] T1. `test/resume-data.test.ts` (pre-build, in `npm test`):
  `resume.json` deep-equals the literal Copy written out in the test;
  `header.name === ui.heroName.en`; the two new `ui` keys have the literal EN
  and RU values; the `#contact` href in `src/pages/index.astro` equals
  `/${resume.file}`; only `scripts/build-resume-pdf.mjs` and
  `scripts/build-mcp-catalog.mjs` reference `resume.json` among `src/`,
  `scripts/` and `worker/`.
- [ ] T2. `test/support/pdf-text.ts`: independent PDF reader (xref-based
  object lookup, FlateDecode via `node:zlib`, content-stream tokenizer, `Tj`
  strings decoded from WinAnsi with escapes); does not import the generator.
- [ ] T3. `test/resume-pdf.test.ts` (post-build): exists; at most 204800
  bytes; one page; A4 MediaBox; `/Title` and `/Author` set; only `Onest-*`
  fonts, each with `/FontFile2`; no standard-14 font; the extracted lines,
  consumed greedily against the expected unit sequence (header, four
  `label: text` contacts, headings, three `aboutParagraphs.en`, experience
  cells, three `capabilityItems.en` term/body, education, seven
  certifications, two languages), match exactly with nothing missing,
  altered, reordered or left over.
- [ ] T4. `test/resume-leak.test.ts` (post-build): no `Libertex`, `Magnit`
  or `\bITM\b` in any `dist/**/*.html`, `dist/mcp-catalog.json` or
  `dist/llms.txt`; no education, certification or language string, and no
  experience years value, from `resume.json` there either.
- [ ] T5. `test/home.test.ts`: the `#contact` section has exactly one
  `a[href="/dmitrii-mashkov-resume.pdf"][download]` with both
  `resumeLinkLabel` `<Lang>` halves, followed by the `resumeLinkNote` pair.
- [ ] T6. `test/llms-txt.test.ts`: the row after the four contact rows is the
  résumé row of task 7.
- [ ] T7. `test/mcp-profile.test.ts` and `test/mcp-compat.test.ts` as in
  tasks 8 and 9; existing catalog byte/size tests updated only for the new
  field.
- [ ] T8. `test/check-dist.test.ts`: stray `.pdf`, missing résumé and
  oversized résumé each produce a problem.
- [ ] T9. Full gate: `npm run build && node scripts/check-dist.mjs &&
  node scripts/check-links.mjs` passes locally, and CI's header and CSP checks
  pass with no new inline script hash.

Reviewer step (not an acceptance criterion): open the built PDF in a desktop
viewer and a browser, check it is one page, readable, text selectable and
copyable, and that "Download résumé (PDF)" on the home page downloads it with
JavaScript disabled.

## Rollback

All changes ship in one release. To roll back, redeploy the previous image tag
with `mctl_rollback_service` (team `labs`, service `portfolio`, target the
prior release, currently `0.1.72`); the Worker is rolled back by its
release-triggered workflow to the previous release, which drops `resume_url`
(clients must treat it as optional anyway). In the repository, revert the
merge commit: the PDF disappears from `dist/` with the generator, and the
link, llms row and catalog field go with it. The recorded fixture
`test/fixtures/mcp-<version>/` from task 1 may stay; it is valid for the
reverted tree.
