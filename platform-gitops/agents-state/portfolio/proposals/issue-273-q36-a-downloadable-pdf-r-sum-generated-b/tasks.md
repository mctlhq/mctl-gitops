# Tasks: issue-273-q36-a-downloadable-pdf-r-sum-generated-b

- [ ] 1. **Record the current MCP fixture before any MCP change** (R21).
  - Run `npm run catalog`, then `node scripts/record-mcp-fixtures.mjs --current`.
  - Commit `test/fixtures/mcp-<package.json version>/`, which is expected to be `mcp-0.1.72`.

  DoD:
  - The directory holds `tools-list.json`, `catalog.json` and `tools-call.json`.
  - `node --test test/mcp-compat.test.ts test/mcp-app-compat.test.ts` passes with no other change.
- [ ] 2. **Add the dependency** (R5).
  - Add `"pdfkit": "0.21.0"` (exact, no caret) to `devDependencies`.
  - Regenerate the lockfile with `npm install --package-lock-only`, never a plain `npm install`.

  DoD:
  - `package-lock.json` has `node_modules/pdfkit` at `0.21.0`, together with its tree.
  - No entry in that tree has `os`, `cpu` or `optionalDependencies`.
  - `npm ci` succeeds.
- [ ] 3. **Add `src/data/resume.json` and `src/lib/resume.ts`** (R11, design.md sections 1 and 2).
  - Write the copy exactly as in R11, with these dashes:
    - U+2013 with a space on each side in the experience years;
    - U+2013 without spaces in `2005–2010`;
    - U+2014 with a space on each side everywhere else.
  - `src/lib/resume.ts` exports `RESUME_FILE` and `RESUME_PATH`.

  DoD: T1 passes.
- [ ] 4. **Add `resumeLinkLabel` and `resumeLinkNote` to `src/i18n/ui.ts`**, with the R16 EN and RU copy exactly. — DoD: `test/ui.test.ts` and T1 pass.
- [ ] 5. **Write `scripts/build-resume.mjs`** (depends on 2, 3, 4), following design.md section 3:
  - A4, `lang: 'en'`, Info Title and Author from `resume.json`, and dates from `metrics.json` `generated_at`;
  - the two `scripts/fonts/onest-latin-{400,700}-normal.ttf` fonts only;
  - the glyph check (R6);
  - the R7 order and only the R8–R11 strings (R12);
  - summary, "What I do" and contacts imported from `src/i18n/ui.ts`;
  - fail on more than 2 pages or more than 204800 bytes;
  - write `dist/dmitrii-mashkov-resume.pdf`;
  - a header comment in the style of `scripts/render-og.mjs`.

  DoD: after `astro build`, the script writes the file with no network access and no system fonts.
- [ ] 6. **Wire up the build** (depends on 5).
  - Change `build` in `package.json` to `astro build && node scripts/render-og.mjs && node scripts/build-resume.mjs && node --test test/approach-platform.test.ts test/home-profile.test.ts test/resume-pdf.test.ts test/resume-leak.test.ts`.
  - Add `test/resume-data.test.ts` to the `test` script's file list.

  DoD: `npm run build` produces the PDF and runs both post-build tests. `Dockerfile` is unchanged.
- [ ] 7. **Add the home page link** (depends on 3, 4; R17). In `src/pages/index.astro`, inside `<section id="contact">` and after `</ul>`, add the `<p class="resume-link">` block from design.md section 4. Make no other change to the page.

  DoD:
  - `dist/index.html` has exactly one `<a href="/dmitrii-mashkov-resume.pdf" download>` inside `#contact`.
  - EN/RU parity holds.
  - The page is under 40960 bytes.
  - `node scripts/check-links.mjs` passes.

  If the cap is exceeded, stop and report. Do not raise the cap.
- [ ] 8. **Add `resume_url` to MCP** (depends on 1, 3; R20). Follow design.md section 6:
  - `scripts/build-mcp-catalog.mjs`: add `profile.resume_url`.
  - `worker/tools.mjs`: add `resume_url: p.resume_url`, with no default.
  - `scripts/mcp-tool-schemas.mjs`: add `resume_url: z.string()` as the last key.
  - Run `npm run catalog` and commit the regenerated `public/mcp-catalog.json`, `worker/catalog.mjs` and `worker/generated/protocol.mjs`.
  - Update `test/mcp-profile.test.ts` (T5).

  DoD:
  - No other tool, description, input schema or instruction text has changed.
  - The profile tests pass.
- [ ] 9. **Apply the compatibility reading of ADR-0007** (depends on 1, 8; R22, R23).
  - Add `allowAddedOutputProperties` to `test/support/mcp-compat.ts`.
  - Use it in the result-validation loop of `test/mcp-compat.test.ts`, and add the negative tests (T8).
  - In `test/mcp-app-compat.test.ts`, strip `resume_url` from the profile `outputSchema` `properties` and `required` before the byte comparison, and update the header comment.
  - Append the EN and RU sentences from design.md section 6 to ADR-0007's compatibility paragraph.

  DoD:
  - `test/mcp-compat.test.ts` passes against `mcp-0.1.63`, `mcp-0.1.67`, `mcp-0.1.68` and the fixture from task 1.
  - `test/mcp-app-compat.test.ts` passes, including both replays.
  - `test/adr.test.ts` passes.
- [ ] 10. **Update llms.txt** (depends on 4; R19). Insert the R19 line after the Telegram row of `public/llms.txt`, then update `test/llms-txt.test.ts` (T6). — DoD: the test passes.
- [ ] 11. **Extend check-dist** (depends on 6; R24, R25).
  - Add `checkResumePdf(allFiles)` and call it from `run()`.
  - Mention it in the success line and the header comment.
  - Add the fixture cases to `test/check-dist.test.ts` (T7).

  DoD:
  - `node scripts/check-dist.mjs` passes on a real build.
  - It fails on each fixture case and names the reason.
  - The sitemap check still passes, with no PDF URL in the sitemap.
- [ ] 12. **Write the PDF tests** (depends on 5, 6; R13, R15). Write `test/support/pdf-text.ts`, `test/resume-pdf.test.ts` and `test/resume-leak.test.ts`, following design.md section 9. The extractor must not import `pdfkit` or `fontkit`.

  DoD:
  - Both tests pass on the real build.
  - The negative cases T2b and T3b fail as intended.
- [ ] 13. **Keep the PDF indexable** (R25). Add an assertion to `test/nginx.test.ts` and one to `test/indexing.test.ts` (T9). — DoD: both pass.
- [ ] 14. **Write ADR-0010** (depends on 2): `src/content/adr/0010-pdf-resume-with-pdfkit.md`, bilingual, as in design.md section 10. It names no employer, certification or university. — DoD: `test/adr.test.ts` passes, and T3 passes over the built ADR page.
- [ ] 15. **Write the journal entry** for this cycle in `src/content/journal/`, in the shape of `2026-12-09-q35-…md`. The bilingual `decided` text names no employer, certification, university or year of employment. — DoD: the journal tests pass, and T3 passes over the built entry page.
- [ ] 16. **Run the final full check** (depends on all).
  - Run `npm run build && node scripts/check-dist.mjs && node scripts/check-links.mjs`.
  - Run the CSP and header checks as CI runs them.

  DoD:
  - Everything passes.
  - `dist/` has no new `.js`.
  - The PDF is at most 200 KiB and at most two pages.

## Tests

- [ ] T1. `test/resume-data.test.ts` (in `npm test`) asserts:
  - `resume.json` equals the R11 copy, with the dash code points asserted;
  - `ui.resumeLinkLabel` and `ui.resumeLinkNote` equal R16;
  - no page, component, layout, lib, MCP-app or worker source, and not `scripts/build-mcp-catalog.mjs`, references `resume.json`;
  - `pdfkit` is pinned as `0.21.0`;
  - no entry in pdfkit's lockfile tree has `os`, `cpu` or `optionalDependencies`;
  - the `build` script runs `build-resume.mjs` after `astro build` and before the post-build tests.
- [ ] T2. `test/resume-pdf.test.ts` (post-build) asserts:
  - at most 2 pages, all A4, at most 204800 bytes, and the file starts with `%PDF-`;
  - Title, Author and `/Lang` as in R2;
  - the extracted text, with whitespace removed, equals the expected sequence with whitespace removed;
  - every extracted line is a substring of the expected sequence joined with single spaces;
  - each source string is reported by name when it is missing.
- [ ] T2b. Negative cases for T2. Build a small PDF with pdfkit inside the test, then feed it to the extractor and comparison. Each of these must make the comparison fail:
  - one string altered;
  - one extra line;
  - one string removed;
  - two strings swapped.
- [ ] T3. `test/resume-leak.test.ts` (post-build) scans `dist/**/*.html`, `dist/mcp-catalog.json`, `dist/llms.txt`, `worker/catalog.mjs` and `worker/generated/protocol.mjs`. It fails on any of:
  - `/Libertex/`, `/Magnit/` or `/\bITM\b/`;
  - a `resume.json` education, certification or language line;
  - an employer other than `mctl.ai`.
- [ ] T3b. A fixture directory with one HTML file that contains `ITM` makes the exported scan function fail.
- [ ] T4. `test/home.test.ts` asserts:
  - `#contact` holds exactly one `<a href="/dmitrii-mashkov-resume.pdf" download>`;
  - the link's content is the `resumeLinkLabel` EN/RU pair, and the `resumeLinkNote` pair follows it;
  - no `<script>` was added.
- [ ] T5. `test/mcp-profile.test.ts` asserts:
  - the profile keys are `['about', 'capabilities', 'contact_note', 'contacts', 'how_i_work', 'resume_url']`;
  - `resume_url` equals `https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf` for `{}`, `{ lang: 'en' }` and `{ lang: 'ru' }`.
- [ ] T6. `test/llms-txt.test.ts` asserts that the new row equals `` `- [${ui.resumeLinkLabel.en}](https://dmitriimashkov.com${RESUME_PATH}): ${ui.resumeLinkNote.en}` `` and directly follows the Telegram row.
- [ ] T7. `test/check-dist.test.ts` uses fixture `dist/` trees with each of these, and each produces its named problem:
  - a second `.pdf`;
  - an oversized PDF;
  - a missing PDF;
  - a file that does not start with `%PDF-`.
- [ ] T8. `test/mcp-compat.test.ts`:
  - It passes against every recorded fixture, including the one from task 1.
  - With `allowAddedOutputProperties` applied to the 0.1.68 profile schema:
    - a result missing `about` is rejected;
    - a result whose `contacts.items[0].url` is a number is rejected;
    - a result with an extra top-level property is accepted.
- [ ] T9. `test/nginx.test.ts` asserts no `X-Robots-Tag` for `.pdf` in `nginx.conf`. `test/indexing.test.ts` asserts no `.pdf` rule in `public/robots.txt`.

Reviewer steps (these are not acceptance criteria):

- Open the PDF in a desktop viewer and check the layout and that the text can be selected.
- Download the file from a browser with JavaScript disabled.
- Confirm the ADR-0007 amendment (R22) is the intended reading.

## Rollback

**Full revert.**
1. Revert the merge commit of this cycle's pull request. That one step removes the generator, the data file, the link, the `llms.txt` row, the `resume_url` field and the ADR-0007 sentence.
2. Release as usual: release-please, then the tag, then the release-deploy dispatch.
3. The release workflow redeploys the Worker with the previous catalog.

**Compatibility after a revert.**
- The fixture recorded in task 1 describes the `tools/list` from before this change, so a revert stays compatible with it.
- Once a later cycle records a fixture that contains `resume_url`, removing the field is no longer a plain revert under ADR-0007. It needs its own decision.

**If only the PDF misbehaves in production** (for example it renders wrongly in a viewer):
- The fastest mitigation is `mctl_rollback_service` to the previous image tag, `0.1.72` or the last good one.
- That leaves the Worker's `resume_url` pointing at a 404 until the next release. This is harmless for a read-only URL.
