# Tasks: issue-273-q36-a-downloadable-pdf-r-sum-generated-b

- [ ] 1. Record the current release's MCP fixtures before changing anything else. Run `node scripts/record-mcp-fixtures.mjs --current` on the unchanged tree; `package.json` is still `0.1.72`. Commit the result on its own. — DoD: `test/fixtures/mcp-0.1.72/{tools-list,catalog,tools-call}.json` exist, and `npm test` passes unchanged.
- [ ] 2. Add `src/lib/resume.mjs` exporting `RESUME_FILE`, `RESUME_PATH`, `RESUME_MAX_BYTES` (204800) and `resumeUrl(site)`. — DoD: the module has no imports, and nothing in it names an employer or any other résumé fact.
- [ ] 3. Add `src/data/resume.json` with `header.title`, `header.location`, `headings`, `experience[]` (`years`, `employer`, `title`), `education[]`, `certifications[]` and `languages[]`. The values are exactly the Copy in requirements.md, with U+2013 and U+2014 as specified. — DoD: the file parses, and T1 passes.
- [ ] 4. Add `pdfkit`, pinned to an exact version, to `devDependencies`. Regenerate `package-lock.json` with `npm install --package-lock-only` only, never a plain `npm install`. — DoD: `npm ci` succeeds, and T2 passes.
- [ ] 5. Write `scripts/build-resume.mjs` (depends on 2, 3, 4) as specified in design.md section 3:
  - exported `resumeBlocks({ ui, resume })`;
  - an Onest-only document with Title and Author set;
  - the one-page guard (`pageAdded` plus `bufferedPageRange`) and the size guard, each exiting 1 without writing;
  - output written to `dist/dmitrii-mashkov-resume.pdf`;
  - the run-only-when-executed-directly guard.

  DoD: after `astro build`, running the script writes a one-page A4 PDF of 200 KiB or less. Temporarily padding the input makes it exit 1 with no file written.
- [ ] 6. Wire up `package.json` scripts (depends on 5):
  - `build` runs `node scripts/build-resume.mjs` after `render-og.mjs`, and adds `test/resume-pdf.test.ts` and `test/resume-leak.test.ts` to the post-build `node --test` list;
  - `test` adds `test/resume-data.test.ts` and `test/resume-lockfile.test.ts`.

  DoD: `npm run build` produces the PDF and runs all four tests.
- [ ] 7. Add `resumeLinkLabel` and `resumeLinkNote` to `src/i18n/ui.ts` with the exact EN and RU Copy. Add the `<p class="contact-resume">` link inside `<section id="contact">` in `src/pages/index.astro` (design.md section 5), with `href={RESUME_PATH}` and the `download` attribute. — DoD: `dist/index.html` contains one `<a href="/dmitrii-mashkov-resume.pdf" download>` inside the contact section. The `.l en` / `.l ru` counts are equal, `dist/index.html` is under 40960 bytes, there is no new `<script>`, and `scripts/check-links.mjs` passes.
- [ ] 8. Add `resume_url` to the MCP surface (depends on 1, 2):
  - `profile.resume_url = resumeUrl(SITE)` in `scripts/build-mcp-catalog.mjs`;
  - `resume_url: z.string()` as the last key of the `portfolio_get_profile` output schema in `scripts/mcp-tool-schemas.mjs`;
  - `resume_url: p.resume_url` as the last key in `worker/tools.mjs`, with no default.

  DoD: `portfolio_get_profile` returns `resume_url: "https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf"` for every `lang`. Nothing else in `worker/` changes.
- [ ] 9. Update the compatibility tests (depends on 1, 8):
  - in `test/support/mcp-compat.ts`, add `withoutAdditionalProperties()` and use it in `test/mcp-compat.test.ts`'s output validation, with the four synthetic cases of design.md section 6;
  - in `test/mcp-app-compat.test.ts`, assert that `resume_url` is present in the `portfolio_get_profile` output `properties` and `required`, then strip it from both before the byte comparison;
  - update `test/mcp-profile.test.ts` for the new key.

  DoD: all three tests pass, and the synthetic negative cases fail for the stated reason.
- [ ] 10. Insert the Copy line into `public/llms.txt` under `## Get in touch`, after the Telegram line, and update `EXPECTED` in `test/llms-txt.test.ts`. — DoD: `test/llms-txt.test.ts` and the `check-dist` llms.txt equality pass.
- [ ] 11. Add `checkResumePdf(allFiles)` to `scripts/check-dist.mjs`: exactly one `.pdf` under `dist/`, it is `dmitrii-mashkov-resume.pdf`, its size is `RESUME_MAX_BYTES` or less, and it starts with `%PDF-`. Call it from `run()` and mention it in the OK line. Add cases to `test/check-dist.test.ts` for an extra PDF, a missing PDF, an oversized PDF and a valid PDF. — DoD: `node scripts/check-dist.mjs` passes on a real build, and each negative case is reported.
- [ ] 12. Write `test/support/pdf-text.ts`, the dependency-free extractor in design.md section 8. — DoD: it imports only `node:` modules, and T4 passes against the built PDF.
- [ ] 13. Documentation (depends on all above):
  - Write `src/content/adr/0010-pdfkit-for-the-resume.md` in Nygard form, EN and RU: Status, Date, Context, Decision, Consequences, Drivers, Revisit criteria. It records why `pdfkit` was chosen: pure JS, Onest subsets with ToUnicode, ATS extraction not resting on repository-owned code, and the extractors rejected for `@napi-rs/canvas`.
  - Append the Copy sentence, EN and RU, to the compatibility paragraph of ADR-0007.
  - Add this cycle's journal entry `src/content/journal/2026-12-<dd>-q36-a-downloadable-pdf-resume.md` following the existing schema and tests.

  Neither the ADR nor the journal entry names an employer, a certification or any other résumé-only fact. DoD: `test/adr.test.ts`, `test/journal*.test.ts` and T5 pass.

## Tests

- [ ] T1. `test/resume-data.test.ts` (in `npm test`) checks the following:
  - `src/data/resume.json` equals literal Copy strings typed in the test: header title and location, the six headings, the four experience rows, education, the seven certifications and the two languages;
  - `ui.heroName.en === 'Dmitrii Mashkov'`;
  - `ui.resumeLinkLabel` and `ui.resumeLinkNote` equal the EN and RU Copy;
  - no file under `src/pages`, `src/components`, `src/layouts` or `scripts/build-mcp-catalog.mjs` references `resume.json`, and only `scripts/build-resume.mjs` and tests do.
- [ ] T2. `test/resume-lockfile.test.ts` (in `npm test`) checks the following:
  - `package.json` `devDependencies.pdfkit` is an exact version, matching `/^\d+\.\d+\.\d+$/`;
  - walking `package-lock.json` from `node_modules/pdfkit` through `dependencies`, every reached entry has no `optionalDependencies`, `os` or `cpu` key, and none has `hasInstallScript: true`;
  - `pdfkit` is not in `dependencies`.
- [ ] T3. `test/resume-generator.test.ts` (in `npm test`, or folded into T1) checks that `resumeBlocks()` order is: name, title, location, four contacts, then Summary with three paragraphs, Experience with four rows of years, employer and title, What I do with three term and body pairs, Education, Certifications and Languages. It also checks that the generator source sets `size: 'A4'`, passes an Onest `font:` and has the `pageAdded` guard.
- [ ] T4. `test/resume-pdf.test.ts` (post-build) uses `test/support/pdf-text.ts` on `dist/dmitrii-mashkov-resume.pdf` and checks the following:
  - `pageCount === 1`, and the MediaBox is A4 within ±0.5 pt;
  - size is 204800 bytes or less;
  - Title is `Dmitrii Mashkov — Résumé` and Author is `Dmitrii Mashkov`;
  - every font is an embedded TrueType subset (`/FontFile2`) whose `/BaseFont` contains `Onest`, with a `/ToUnicode`, and there is no standard-14 font;
  - the link URIs are exactly the four `contactItems.en` hrefs;
  - the greedy fragment match of design.md section 9 consumes all fragments against the ordered sources exactly;
  - the extractor source imports neither `pdfkit` nor `fontkit`.

  Synthetic cases on the matcher: a fragment with one changed character, a dropped fragment and an extra fragment each fail.
- [ ] T5. `test/resume-leak.test.ts` (post-build) scans every `dist/**/*.html`, `dist/mcp-catalog.json` and `dist/llms.txt` with `/Libertex/`, `/Magnit/` and `/\bITM\b/`, and fails naming the file and the term. It also checks that the scan found at least one HTML file plus the catalog and llms.txt. A synthetic case shows each pattern matches a planted string, and that `\bITM\b` does not match inside a longer word.
- [ ] T6. `test/check-dist.test.ts`: the new PDF cases from task 11.
- [ ] T7. `test/mcp-compat.test.ts`, `test/mcp-app-compat.test.ts`, `test/mcp-profile.test.ts`, `test/llms-txt.test.ts`: as updated in tasks 9 and 10. All existing MCP tests pass, including those for fixture 0.1.72.
- [ ] T8. The existing gates pass: `npm run build`, `node scripts/check-dist.mjs`, `node scripts/check-links.mjs`, `node scripts/check-headers.mjs`, `node scripts/csp-hash.mjs`, the wrangler dry-run and `scripts/check-worker-bundle.mjs`.
- [ ] T9. Reviewer step, not an acceptance criterion: open the PDF in a viewer and an ATS-style text extractor (for example `pdftotext`), confirm it reads as one clean page, and confirm the download link works in a browser with JavaScript disabled.

## Rollback

- If a release with the PDF misbehaves, roll back the deployment with `mctl_rollback_service` to `0.1.72`, the image without the PDF.
- To remove the feature, revert the merge commit. That removes the PDF, the link, the `llms.txt` line and `resume_url`.
- Removing `resume_url` after a release that carried it is a breaking MCP change under ADR-0007, since the newer recorded fixture would then fail. A revert must therefore land before that release's fixture is recorded. If it has already been recorded, revert only the content (PDF and link), keep the `resume_url` field in the MCP output, and decide its future in a new cycle.
- The `test/fixtures/mcp-0.1.72/` fixtures are harmless to keep on a revert.
