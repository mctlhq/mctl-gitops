# Tasks: issue-273-q36-a-downloadable-pdf-r-sum-generated-b

- [ ] 1. **Record the current MCP fixture before touching anything MCP-related.** Run `node scripts/record-mcp-fixtures.mjs --current` (prebuild first, so that `worker/generated/protocol.mjs` is current) and commit `test/fixtures/mcp-<package.json version>/`. — DoD: the new fixture directory exists with `tools-list.json`, `catalog.json` and `tools-call.json`, and `node --test test/mcp-compat.test.ts` passes unchanged.
- [ ] 2. **Add the dependency.** Add `"pdfkit": "0.21.0"` (exact, no caret) to `devDependencies` in `package.json` and regenerate the lockfile with `npm install --package-lock-only`, never a plain `npm install`. — DoD: `package-lock.json` contains `node_modules/pdfkit` at 0.21.0 and its tree (`fontkit`, `fflate`, `linebreak`, `png-js`, `@noble/hashes`, `@noble/ciphers`, …). No entry in that tree has `os`, `cpu` or `optionalDependencies`, and `npm ci` succeeds.
- [ ] 3. **Add `src/data/resume.json` and `src/lib/resume.ts`.** Use the shape in design.md section 1, with the copy of requirements R11 character for character. Experience years use U+2013 with spaces, `2005–2010` uses U+2013 without spaces, and every other dash is U+2014 with spaces. `src/lib/resume.ts` exports `RESUME_FILE = 'dmitrii-mashkov-resume.pdf'` and `RESUME_PATH`. — DoD: `test/resume-data.test.ts` (T1) passes.
- [ ] 4. **Add `resumeLinkLabel` and `resumeLinkNote` to `src/i18n/ui.ts`** (depends on 3), with the EN/RU copy of R16 exactly. — DoD: `test/ui.test.ts` and T1 pass.
- [ ] 5. **Write `scripts/build-resume.mjs`** (depends on 2, 3). Follow design.md section 3:
  - pdfkit, A4, `lang: 'en'`, Info Title from `resume.json` `document.title` and Author from `header.name`, `CreationDate` and `ModDate` from `metrics.json` `generated_at`;
  - only the two `scripts/fonts/onest-latin-{400,700}-normal.ttf` fonts;
  - check that a glyph exists for every code point (R6);
  - the content order of R7 and only the strings of R8 to R11 (R12), with summary, "What I do" and contacts imported from `src/i18n/ui.ts`;
  - fail on more than 2 pages or more than 204800 bytes;
  - write `dist/dmitrii-mashkov-resume.pdf`.

  Add a header comment in the style of `scripts/render-og.mjs`. — DoD: `node scripts/build-resume.mjs` after `astro build` writes the file. It runs on the Docker builder stage without network access or system fonts.
- [ ] 6. **Wire up the build** (depends on 5). Change `package.json` `build` to `astro build && node scripts/render-og.mjs && node scripts/build-resume.mjs && node --test test/approach-platform.test.ts test/home-profile.test.ts test/resume-pdf.test.ts test/resume-leak.test.ts`. Add `test/resume-data.test.ts` to the `test` script's file list. — DoD: `npm run build` produces the PDF and runs both post-build tests; `Dockerfile` is unchanged.
- [ ] 7. **Add the home page link** (depends on 3, 4). In `src/pages/index.astro`, inside `<section id="contact">` after the `</ul>`, add `<p class="resume-link"><a href={RESUME_PATH} download><Lang …resumeLinkLabel… /></a>{' '}<Lang …resumeLinkNote… /></p>`. Make no other change to the page except, if needed, one spacing rule in the existing stylesheet. Extend `test/home.test.ts` with T4. — DoD: `dist/index.html` has exactly one `<a href="/dmitrii-mashkov-resume.pdf" download>` inside `#contact`, the EN/RU parity holds, the page is under 40960 bytes, and `node scripts/check-links.mjs` passes. If the page exceeds the cap, stop and report; do not raise the cap.
- [ ] 8. **MCP `resume_url`** (depends on 1, 3).
  - `scripts/build-mcp-catalog.mjs`: add `resume_url: \`${SITE}${RESUME_PATH}\`` to `profile`.
  - `worker/tools.mjs` `portfolio_get_profile.run`: add `resume_url: p.resume_url`.
  - `scripts/mcp-tool-schemas.mjs`: add `resume_url: z.string()` to the profile `outputSchema`.
  - Run `npm run catalog` and commit the regenerated `public/mcp-catalog.json`, `worker/catalog.mjs` and `worker/generated/*`.
  - Update `test/mcp-profile.test.ts`'s key list and add T5.

  — DoD: `test/mcp-compat.test.ts` passes against every fixture including the one from task 1, as do `test/mcp-profile.test.ts`, `test/mcp-parity.test.ts`, `test/mcp-size.test.ts`, `test/mcp-fixtures.test.ts` and `test/mcp-catalog-bytes.test.ts`. No other tool, description or input schema changed.
- [ ] 9. **llms.txt** (depends on 4). Insert `- [Download résumé (PDF)](https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf): One page, in English.` after the Telegram row of `public/llms.txt`. Update `EXPECTED` in `test/llms-txt.test.ts` and add T6. — DoD: `test/llms-txt.test.ts` passes.
- [ ] 10. **Extend check-dist** (depends on 6). Add `checkResumePdf(allFiles)` to `scripts/check-dist.mjs` and call it from `run()`: exactly one `.pdf` (`dist/<RESUME_FILE>`), present, at most `MAX_RESUME_BYTES = 204800`, starting with `%PDF-`. Mention it in the success line and the header comment. Add fixture cases to `test/check-dist.test.ts` (T7). — DoD: `node scripts/check-dist.mjs` passes on a real build and fails, naming the reason, on each fixture case. The sitemap check still passes with no PDF URL.
- [ ] 11. **Write the PDF tests** (depends on 5, 6): `test/support/pdf-text.ts`, `test/resume-pdf.test.ts` (T2) and `test/resume-leak.test.ts` (T3), following design.md section 9. The extractor must not import `pdfkit` or `fontkit`. — DoD: both tests pass on the real build, and both fail when a fixture PDF or HTML is deliberately altered (T2b, T3b).
- [ ] 12. **Keep the PDF indexable** (R23). Add an assertion to `test/nginx.test.ts` that `nginx.conf` has no `X-Robots-Tag`, and one to `test/indexing.test.ts` that `public/robots.txt` mentions no `.pdf`. — DoD: both pass.
- [ ] 13. **Write ADR-0010** (depends on 2): `src/content/adr/0010-pdf-resume-with-pdfkit.md`, bilingual, Nygard form with Drivers and Revisit criteria, as in design.md section 10. It names no employer, certification or university. — DoD: `test/adr.test.ts` passes, and T3 passes over the built ADR page.
- [ ] 14. **Write the journal entry** for this cycle in `src/content/journal/`, in the shape of `2026-12-09-q34-…md`, with `issue: https://github.com/mctlhq/portfolio/issues/273` and `proposal_slug: issue-273-q36-a-downloadable-pdf-r-sum-generated-b`. The bilingual `decided` text names no employer, certification, university or year of employment. — DoD: the journal tests pass, and T3 passes over the built entry page.
- [ ] 15. **Final full check** (depends on all). Run `npm run build && node scripts/check-dist.mjs && node scripts/check-links.mjs`, and the existing CSP and header checks as CI runs them. — DoD: all green, `dist/` contains no new `.js`, and the PDF is at most 200 KiB and at most two pages.

## Tests

- [ ] T1. `test/resume-data.test.ts` (in `npm test`). It asserts:
  - `src/data/resume.json` equals the R11 copy literally, with the U+2013 and U+2014 code points checked explicitly;
  - `ui.resumeLinkLabel` and `ui.resumeLinkNote` equal the R16 copy;
  - no file under `src/pages`, `src/components`, `src/layouts`, `src/lib`, `src/mcp-app`, `worker/`, or `scripts/build-mcp-catalog.mjs` references `resume.json`;
  - `pdfkit` is pinned as exactly `0.21.0` in `devDependencies`;
  - the lockfile entries of pdfkit's tree carry no `os`, `cpu` or `optionalDependencies`;
  - the `build` script runs `build-resume.mjs` after `astro build` and before the post-build tests.
- [ ] T2. `test/resume-pdf.test.ts` (post-build). It asserts:
  - at most 2 pages, all A4, at most 204800 bytes, starts with `%PDF-`;
  - Title `Dmitrii Mashkov — Résumé`, Author `Dmitrii Mashkov`, Lang `en`;
  - extracted text, whitespace removed, equals the expected sequence (header, the four contact texts, then sections in R7 order, built from `aboutParagraphs.en`, `capabilityItems.en`, `contactItems.en` and `resume.json`), whitespace removed;
  - every extracted line is a substring of the expected sequence joined by single spaces;
  - each missing source string is reported by name.
- [ ] T2b. Negative cases for the extractor and comparison, using a small fixture PDF generated in the test with pdfkit (one string altered, one extra line, one string removed). Each must make the comparison fail.
- [ ] T3. `test/resume-leak.test.ts` (post-build). Over every `dist/**/*.html`, `dist/mcp-catalog.json`, `dist/llms.txt`, `public/mcp-catalog.json` and `worker/catalog.mjs`, it asserts:
  - no `/Libertex/`, no `/Magnit/`, no `/\bITM\b/`;
  - none of the `resume.json` education, certification or language strings;
  - no employer value other than `mctl.ai`.
- [ ] T3b. A fixture directory with one HTML file containing `ITM` makes the scan function fail.
- [ ] T4. `test/home.test.ts`: the built `#contact` section contains exactly one `<a href="/dmitrii-mashkov-resume.pdf" download>`, whose content is the `resumeLinkLabel` EN/RU pair. The `resumeLinkNote` EN/RU pair follows it. No `<script>` was added.
- [ ] T5. `test/mcp-profile.test.ts`: the profile keys are `['about', 'capabilities', 'contact_note', 'contacts', 'how_i_work', 'resume_url']`. `resume_url === 'https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf'` for `{}`, `{ lang: 'en' }` and `{ lang: 'ru' }`.
- [ ] T6. `test/llms-txt.test.ts`: the new row equals `` `- [${ui.resumeLinkLabel.en}](https://dmitriimashkov.com${RESUME_PATH}): ${ui.resumeLinkNote.en}` `` and directly follows the Telegram row.
- [ ] T7. `test/check-dist.test.ts`: fixture `dist/` trees with a second `.pdf`, an oversized PDF, a missing PDF and a file not starting with `%PDF-` each produce the named problem.
- [ ] T8. `test/mcp-compat.test.ts` passes against `mcp-0.1.63`, `mcp-0.1.67`, `mcp-0.1.68` and the fixture recorded in task 1.
- [ ] T9. `test/nginx.test.ts` and `test/indexing.test.ts`: no `X-Robots-Tag` in `nginx.conf`, and no `.pdf` rule in `public/robots.txt`.

Reviewer steps (not acceptance criteria): open the PDF in a desktop viewer and check the layout and that the text can be selected; check that the download works in a browser with JavaScript disabled.

## Rollback

Revert the merge commit of this cycle's pull request. That removes the generator, the data file, the link, the `llms.txt` row and the `resume_url` field in one step. Then release as usual: release-please, the tag, and `mctl_deploy_service`. The existing release workflow redeploys the Worker with the previous catalog. The fixture recorded in task 1 describes the tools/list from before this change, so a revert stays compatible with it. Once a later cycle records a fixture that contains `resume_url`, removing the field is no longer a plain revert under ADR-0007; it needs its own decision. If the PDF alone misbehaves in production (for example it renders wrongly in a viewer), the fastest mitigation is `mctl_rollback_service` to the previous image tag (`0.1.71` or the last good one). That leaves the Worker's `resume_url` pointing at a 404 until the next release, which is harmless for a read-only URL.
