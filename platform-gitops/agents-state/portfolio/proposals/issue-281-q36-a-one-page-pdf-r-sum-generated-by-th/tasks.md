# Tasks: issue-281-q36-a-one-page-pdf-r-sum-generated-by-th

Keep this run small. There are six implementation tasks; the tests below are
part of them. If the budget runs short, drop T4 first and nothing else.
Never shorten or reword copy to make the PDF fit.

- [ ] 1. Add `src/data/resume.json` with exactly the JSON in design.md section
  1: name, role, location, headings, experience, education, certifications,
  languages and metadata. Use the literal U+2013 `–` and U+2014 `—`
  characters. — DoD: the file parses as JSON, and every string equals the
  design.md block character for character.
- [ ] 2. Add `"pdfkit": "0.21.0"` (exact, no `^`) to `devDependencies` in
  `package.json`. Regenerate the lockfile with
  `npm install --package-lock-only` only, never a plain `npm install`. Then
  run `npm ci`. — DoD:
  - `package-lock.json` contains `node_modules/pdfkit` at `0.21.0`;
  - no entry in its closure has `os`, `cpu` or a non-empty
    `optionalDependencies`;
  - `npm ci` succeeds.
- [ ] 3. Write `scripts/render-resume.mjs` as described in design.md section 2
  (depends on 1, 2):
  - `PDFDocument` with `size: 'A4'`, `font:` set to the Onest 400 TTF path,
    `info.Title`/`info.Author` from `resume.json` `metadata`, and
    `bufferPages: true`;
  - the two Onest faces registered from `scripts/fonts/`;
  - a `pageAdded` overflow flag;
  - the drawing order of the design, with no separator or bullet glyphs and
    contact runs linked to their `href`;
  - an in-memory buffer, written to `dist/dmitrii-mashkov-resume.pdf` only
    when there is exactly one page. Otherwise it removes any existing file,
    prints `render-resume: content does not fit on one A4 page` and exits
    non-zero.

  Wire it into `build` after `node scripts/render-og.mjs`, as in design.md.
  You may tune type size and spacing down to the stated floor (body 8.5 pt,
  headings 10 pt, margins 28 pt). If it still overflows, stop and report; do
  not change copy. — DoD: `npm run build` produces a one-page A4 file of at
  most 204800 bytes, and a forced overflow (local experiment only, not
  committed) leaves no file and a non-zero exit.
- [ ] 4. Add `checkResumePdf(allFiles)` to `scripts/check-dist.mjs`, called
  from `run()`, with the five problems of design.md section 3. Add a header
  comment paragraph naming issue #281. — DoD: `node scripts/check-dist.mjs`
  passes on a real build and reports each problem when provoked.
- [ ] 5. Add the tests of design.md section 4:
  - `test/resume-pdf.test.ts` and `test/resume-leak.test.ts`, appended to the
    `node --test` list inside the `build` script;
  - `test/resume-source.test.ts`, appended to the `test` script list.

  (Depends on 1-4.) — DoD:
  - the PDF test's reader imports only `node:` modules, never `pdfkit` or
    `fontkit`;
  - all three files pass on a real build;
  - temporarily editing one word of a `resume.json` string after the build,
    or swapping two certifications, makes `test/resume-pdf.test.ts` fail
    (local check, not committed).
- [ ] 6. Add `src/content/adr/0010-pdfkit-for-the-resume-pdf.md` and the
  journal entry
  `src/content/journal/<UTC date>-q36-a-one-page-pdf-resume.md`. Copy the
  frontmatter and EN/RU bodies verbatim from design.md sections 5 and 6, with
  the ADR heading markup of `0009-mcp-app-on-the-site.md`. — DoD:
  - `npm test` passes (`test/adr.test.ts`, `test/journal*.test.ts`,
    `test/colophon.test.ts`);
  - neither file contains an employer, certification or university name;
  - exactly one journal entry is `in_progress`.

## Tests

- [ ] T1. `test/resume-pdf.test.ts` (post-build). Fails if:
  - the page count is not 1, or the MediaBox is not A4;
  - the Title is not `Dmitrii Mashkov — Résumé`, or the Author is not
    `Dmitrii Mashkov`;
  - the whitespace-stripped concatenation of extracted runs differs from the
    whitespace-stripped concatenation of the expected sequence (header, then
    `ui.ts` contact texts, summary, experience rows, capabilities, education,
    certifications, languages, with their headings);
  - any font is not an embedded subset with `FontFile2` and `ToUnicode`, or
    any Type1/Helvetica font is present;
  - the four link URIs are not the `contactItems.en` hrefs in order;
  - the file is over 204800 bytes.
- [ ] T2. `test/resume-leak.test.ts` (post-build). Fails if `Libertex`,
  `Magnit` or `\bITM\b` appears in any `dist/**/*.html`, in
  `dist/mcp-catalog.json` or in `dist/llms.txt`, or if either of those two
  files is missing.
- [ ] T3. `test/resume-source.test.ts` (`npm test`). Fails in each of these
  cases:
  - `pdfkit` is not pinned exactly to `0.21.0`;
  - any lockfile entry in the closure of `pdfkit` declares `os`, `cpu` or a
    non-empty `optionalDependencies`;
  - any file under `src/`, `scripts/` or `worker/` other than
    `scripts/render-resume.mjs` mentions `resume.json`.
- [ ] T4. `test/check-dist.test.ts`: a stray `dist/stray.pdf` plus an
  oversized résumé PDF produce both problems, and the default fixture
  reports the missing résumé PDF.
- [ ] T5. Regression, no new code. These must pass unchanged:
  - `npm test`;
  - `npm run build`;
  - `node scripts/check-dist.mjs`;
  - `node scripts/check-links.mjs`;
  - the CSP and header tests;
  - `git diff --stat` shows no change to `Dockerfile`,
    `src/pages/index.astro`, `src/i18n/ui.ts`, `public/llms.txt`, `worker/` or
    any MCP fixture.

Reviewer steps, not acceptance criteria:
- open the PDF in a viewer and an ATS parser, and select text;
- confirm the layout reads well.

## Rollback

Revert the merge commit. This removes:
- `src/data/resume.json` and `scripts/render-resume.mjs`;
- the three new tests;
- the `check-dist` addition;
- the `pdfkit` lockfile entries;
- ADR-0010 and the journal entry.

Release the revert through release-please and deploy that tag with
`mctl_deploy_service action=deploy`, or call `mctl_rollback_service` to
`0.1.72` (the tag in `services/labs/portfolio/values.yaml` today). Nothing
links to the PDF in this cycle, so removing it breaks no page. No data or
configuration migration needs undoing.
