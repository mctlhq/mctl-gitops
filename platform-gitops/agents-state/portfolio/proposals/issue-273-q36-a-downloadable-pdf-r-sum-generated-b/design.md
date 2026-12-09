# Design: issue-273-q36-a-downloadable-pdf-r-sum-generated-b

## Current state

### Build pipeline

- `package.json` (version `0.1.72`):
  - `prebuild` runs `npm run vendor && npm run catalog && npm test`.
  - `build` runs `astro build && node scripts/render-og.mjs && node --test test/approach-platform.test.ts test/home-profile.test.ts`. The tests at the end of `build` are where tests that need `dist/` already run.
- `Dockerfile`:
  - The builder stage is `node:26-alpine@sha256:c6ad9e…`.
  - It runs `npm ci`, then `npm run build && node scripts/check-dist.mjs && node scripts/csp-hash.mjs …`.
  - The runtime stage copies `dist/` into `nginx-unprivileged`.

### Precedent for a build-time binary artifact

- `scripts/render-og.mjs` renders `public/og.svg` to `dist/og.png` after `astro build` with `@resvg/resvg-wasm`. Its header comment explains why only pure JS or WASM packages are acceptable (the lockfile hazard in `AGENTS.md`).
- It uses the build-only fonts `scripts/fonts/onest-latin-400-normal.ttf` (32824 bytes) and `scripts/fonts/onest-latin-700-normal.ttf` (32940 bytes).
  - `scripts/vendor-assets.mjs` produces them from the SHA-256-verified `@fontsource/onest` tarball.
  - They are never served.
- I parsed both TTFs' `cmap` tables. Both contain U+2013, U+2014 and U+00E9.
- Every character of `aboutParagraphs.en`, `capabilityItems.en` and `contactItems.en[].text` lies in U+0000-00FF or U+2000-206F, so these TTFs cover it. I checked this with a script over `src/i18n/ui.ts`.

### Strings (`src/i18n/ui.ts`)

- `aboutParagraphs.en`: 3 paragraphs. They describe employers only anonymously.
- `capabilityItems.en`: 3 `{ term, body }` entries.
- `contactItems.en`: 4 `{ label, href, text }` entries.
- `contactHeading` and `contactIntro` are at line 177 onward.
- No résumé string exists yet.
- A search of `src/`, `public/`, `worker/` and `scripts/` finds no `Libertex`, `Magnit` or whole-word `ITM` today.

### Home contact section (`src/pages/index.astro`, lines 84-95)

- `<section id="contact" tabindex={contactFocusTabIndex}>` holds an `<h2>`, an intro `<p>` and `<ul class="contact-list">`. Each contact item is rendered through `<Lang en ru>`.
- `scripts/check-dist.mjs` enforces EN/RU span parity and `MAX_INDEX_BYTES = 40 * 1024` (line 50).

### check-dist (`scripts/check-dist.mjs`)

- `run()` is at line 1284.
- It checks `.js`, `.html`, the sitemap and `og.png` (lines 632-654), plus the MCP catalog.
- Nothing mentions `.pdf`.

### MCP (ADR-0007)

- `scripts/build-mcp-catalog.mjs` builds `profile` at lines 196-202 with the keys `about`, `capabilities`, `how_i_work`, `contacts` and `contact_note`.
- `worker/tools.mjs` `portfolio_get_profile` is at line 191. Its `run` maps `catalog.profile` field by field to the result (for example `contact_note` at line 203).
- `DESCRIPTIONS.portfolio_get_profile` is at line 47.
- `scripts/mcp-tool-schemas.mjs` (lines 169-193) declares the profile `outputSchema` as nested `z.object`s. zod emits these as `additionalProperties: false`.
- `test/mcp-profile.test.ts` line 17 asserts the exact sorted key list of the profile.

### MCP compatibility tests (the two that this change collides with)

- **`test/mcp-compat.test.ts`.** For each `test/fixtures/mcp-*`, it does two things:
  - It runs `compatProblems` from `test/support/mcp-compat.ts`, which checks for removed, retyped and newly required properties. That check does not look at `additionalProperties`.
  - It validates every current result against the fixture's `outputSchema` with `@cfworker/json-schema`.

  The fixtures are `mcp-0.1.63`, `mcp-0.1.67` and `mcp-0.1.68`. Only 0.1.68 lists `portfolio_get_profile`. Its output schema has `additionalProperties: false` at the top level and on every nested object. A `resume_url` in the result fails the second check.
- **`test/mcp-app-compat.test.ts`.**
  - It asserts that the current `tools/list`, with `_meta` removed, equals `test/fixtures/mcp-0.1.68/tools-list.json` byte for byte. A new output property changes those bytes.
  - It also replays `tools-call.json` against the frozen 0.1.68 `catalog.json` and expects identical response bytes.
- **`scripts/record-mcp-fixtures.mjs --current`** writes `test/fixtures/mcp-<version>/` with `tools-list.json`, `catalog.json` and `tools-call.json`.

### llms.txt

- `public/llms.txt` is a static file.
- `## Get in touch` ends with the Telegram row, which is followed by `## MCP`.
- `test/llms-txt.test.ts` holds the expected text; the Telegram row is at line 32.

### Content conventions

- ADRs are bilingual Nygard files with `<div class="l en">` and `<div class="l ru" lang="ru">` blocks. The latest is `0009-mcp-app-on-the-site.md`, so the next number is 0010.
- The latest journal entry is `2026-12-09-q35-the-mcp-app-rate-limit-message-clears.md`, which uses the frontmatter `issue`, `proposal_slug`, `pr`, `release`, `status`, `visibility`, `indexing`, `title`, `seoTitle`, `decided`, timestamps and `interventions`.
- ADRs and journal entries render as public HTML. The leak test therefore covers them.

### The pdfkit dependency

- `npm view pdfkit` reports version `0.21.0`.
- Its dependencies are `fflate`, `png-js`, `fontkit@^3`, `linebreak`, `@noble/hashes` and `@noble/ciphers`.
- It has no `optionalDependencies`.

Deployed state checked:

- `$MCTL_GITOPS_ROOT/services/labs/portfolio/values.yaml`:
  - tenant `labs`, service `portfolio`;
  - `image.tag: "0.1.72"`;
  - ingress hosts include `dmitriimashkov.com`, with TLS.

  The absolute URL `https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf` will therefore be served by the same nginx container that serves the site.
- `gh issue view 272 --repo mctlhq/portfolio`: state `CLOSED`, so the issue's precondition is met.
- I made no mctl MCP calls. The gitops file answered the only deployed-state question this design depends on, which is the public host. I did not observe runtime behaviour, such as whether an edge in front of the site rewrites `.pdf` responses.

## Proposed solution

### 1. Data: `src/data/resume.json`

```json
{
  "document": { "title": "Dmitrii Mashkov — Résumé", "lang": "en" },
  "header": { "name": "Dmitrii Mashkov", "role": "Senior Platform Engineer", "location": "Podgorica, Montenegro" },
  "headings": { "summary": "Summary", "experience": "Experience", "whatIDo": "What I do", "education": "Education", "certifications": "Certifications", "languages": "Languages" },
  "experience": [
    { "years": "2026 – present", "employer": "mctl.ai", "title": "Creator and sole engineer" },
    { "years": "2021 – present", "employer": "Libertex Group", "title": "Software Engineer" },
    { "years": "2020 – 2021", "employer": "ITM — the IT company of the Magnit retail chain", "title": "Development Team Lead" },
    { "years": "2017 – 2020", "employer": "ITM", "title": "Software Engineer" }
  ],
  "education": ["Kuban State University — Applied Mathematics, 2005–2010"],
  "certifications": [
    "Nebius AI Leader — 2026",
    "Nebius Agentic AI Builder — 2026",
    "Nebius AI CloudOps Engineer — 2026",
    "Agentic Web Search (Nebius Academy, with Tavily) — 2026",
    "Google Associate Cloud Engineer — 2025",
    "PCAP, Certified Associate in Python Programming — 2022",
    "PCEP, Certified Entry-Level Python Programmer — 2022"
  ],
  "languages": [
    "English — working language: daily written and spoken use in an international team",
    "Russian — native"
  ]
}
```

- The Info `Author` is `header.name`, so the name is stored once.
- The summary, "What I do" and contacts are not copied into this file. The generator imports them from `src/i18n/ui.ts`.
- No `.astro`, `src/lib`, `src/mcp-app`, `worker/` or `scripts/build-mcp-catalog.mjs` code imports this file. A source test asserts that.

### 2. Shared path: `src/lib/resume.ts`

```ts
export const RESUME_FILE = 'dmitrii-mashkov-resume.pdf';
export const RESUME_PATH = `/${RESUME_FILE}`;
```

- The module holds no résumé data, only the file name.
- `index.astro`, `scripts/build-mcp-catalog.mjs`, `scripts/build-resume.mjs` and `scripts/check-dist.mjs` import it. `check-dist` already imports `../src/lib/*.ts` modules this way.

### 3. Generator: `scripts/build-resume.mjs`

**Wiring.** The generator runs after `astro build`. The new `build` script is:

`astro build && node scripts/render-og.mjs && node scripts/build-resume.mjs && node --test test/approach-platform.test.ts test/home-profile.test.ts test/resume-pdf.test.ts test/resume-leak.test.ts`

**Document setup.**
- It uses pdfkit 0.21.0: `new PDFDocument({ size: 'A4', margins: { top: 40, bottom: 40, left: 48, right: 48 }, lang: 'en', displayTitle: true, info: { Title, Author, CreationDate, ModDate } })`.
- It registers the two Onest TTFs as `Onest` and `Onest-Bold`. Nothing calls `doc.font()` with a standard-14 name, so pdfkit's bundled AFM Helvetica is never drawn and no system font is used.
- `CreationDate` and `ModDate` are `new Date(metrics.generated_at)` from `src/data/metrics.json`. The output is reproducible for a given snapshot, and no wall-clock time is written.

**Glyph check.** Before drawing, the generator collects every string it will draw. It opens each TTF with the `fontkit` that pdfkit depends on and calls `hasGlyphForCodePoint` for every code point. On a miss it throws `build-resume: no glyph for U+XXXX in "<string>"` (R6).

**Layout.** One column, set in Onest. Each string is drawn with a single `doc.text()` call so that pdfkit wraps it inside the column. There is no `continued` chaining, which could merge strings, and no hyphenation.
- **Header.** The name in Onest-Bold 20 pt; role and location in Onest 11 pt, each on its own line. Then the four `contactItems.en[i].text` in Onest 9 pt. Each is drawn with `{ link: href }`, one per line or two per line at fixed x positions.
- **Section headings.** Onest-Bold 11 pt with a gap above. Any rule under a heading is a vector line, not text.
- **Summary.** Each paragraph in Onest 9.5 pt.
- **Experience.** `years` at the left margin in a fixed-width column; `employer` in Onest-Bold to the right of it; `title` on the next line at the same x. No separator glyphs.
- **What I do.** `term` in Onest-Bold, then `body` in Onest.
- **Education, Certifications, Languages.** One string per line. Any list marker is a small vector circle, never a glyph (R12).

**Size and output.**
- The target is one page. pdfkit adds a second page when the content overflows, which R2 allows. If a third page appears, the generator fails with `build-resume: N pages, at most 2 allowed`.
- It writes `dist/dmitrii-mashkov-resume.pdf` and fails if the file exceeds 204800 bytes. pdfkit subsets embedded TTFs, so the expected size is tens of KB.
- The file starts with a header comment in the style of `scripts/render-og.mjs` that explains the dependency choice.

### 4. Home page link

In `src/pages/index.astro`, inside `<section id="contact">`, after `</ul>`:

```astro
<p class="resume-link">
  <a href={RESUME_PATH} download><Lang en={ui.resumeLinkLabel.en} ru={ui.resumeLinkLabel.ru} /></a>{' '}
  <Lang en={ui.resumeLinkNote.en} ru={ui.resumeLinkNote.ru} />
</p>
```

- This is plain HTML, so it works with JavaScript disabled and adds no script.
- It adds two balanced `.l.en` / `.l.ru` pairs.
- No style is needed. If spacing needs one, it is a single rule in the existing page stylesheet.
- `scripts/check-links.mjs` resolves the link against `dist/`, because the generator runs inside `npm run build`.

### 5. `src/i18n/ui.ts`

Add `resumeLinkLabel` and `resumeLinkNote` after `contactItems`, with the EN/RU copy of R16 exactly.

### 6. MCP

**Order of work.**
1. Record first (R21). Run `npm run catalog`, then `node scripts/record-mcp-fixtures.mjs --current` before any MCP edit. This writes `test/fixtures/mcp-0.1.72/` with `tools-list.json`, `catalog.json` and `tools-call.json`.
2. Then make the MCP changes below.

**`scripts/build-mcp-catalog.mjs`.** Add `resume_url: \`${SITE}${RESUME_PATH}\`` as the last key of `profile`. Use the script's existing site-origin constant, whatever its exact name, so the value is `https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf`. This script reads no résumé data.

**`worker/tools.mjs` `portfolio_get_profile.run`.**
- Add `resume_url: p.resume_url` as the last key.
- Do not use a fallback or default. With the frozen 0.1.68 catalog the value is `undefined`, `JSON.stringify` drops it, and the replay in `test/mcp-app-compat.test.ts` keeps answering the recorded bytes (R23).
- Nothing else in `worker/` changes, including `DESCRIPTIONS` and `INSTRUCTIONS`.

**`scripts/mcp-tool-schemas.mjs`.** Add `resume_url: z.string()` as the last key of the profile `outputSchema`.

**Regenerated files.** `npm run catalog` regenerates `public/mcp-catalog.json`, `worker/catalog.mjs` and `worker/generated/protocol.mjs`. Commit them.

**Compatibility, R22: `test/support/mcp-compat.ts`.**
- Add `export function allowAddedOutputProperties(schema)`. It returns a deep copy of `schema` with every `additionalProperties: false` removed, recursively through `properties`, `items` and `anyOf`. Nothing else changes: `type`, `required` and `enum` stay as they were.
- In `test/mcp-compat.test.ts`, the result-validation loop uses `new Validator(allowAddedOutputProperties(tool.outputSchema), '2020-12')`.
- New tests in the same file prove that the relaxed validator still rejects the cases the rule forbids. Each case uses the 0.1.68 profile schema and a real profile result:
  - a result missing `about`;
  - a result whose `contacts.items[0].url` is a number;
  - a result with an extra property, which is accepted.

**Compatibility, R22: amendment to ADR-0007.** Append one sentence to the compatibility paragraph (line 64, EN) and its RU counterpart (line 82):

- EN: `Adding an output property is checked as allowed: results are validated against a recorded output schema with additionalProperties ignored, so a client that cached an older tools/list and rejects unknown properties has to list the tools again after such a release.`
- RU: `Добавление выходного свойства проверяется как допустимое: результаты сверяются с записанной выходной схемой без учёта additionalProperties, поэтому клиент, который сохранил более старый tools/list и отклоняет неизвестные свойства, после такого релиза должен запросить список инструментов заново.`

`additionalProperties` and `tools/list` are set as inline code in the ADR, as the paragraph already does for `test/fixtures/`.

**Compatibility, R23: `test/mcp-app-compat.test.ts`.**
- Before the byte comparison, alongside `delete tool._meta`, remove `resume_url` from `portfolio_get_profile`'s `outputSchema.properties` and from its `required` array.
- Update the header comment to say that the comparison also strips the Q36 `resume_url` addition.
- The comparison otherwise stays byte for byte. Because the new key is appended last in both places, removing it restores the recorded bytes.

**Profile tests.** In `test/mcp-profile.test.ts`:
- The sorted key list gains `resume_url`.
- A new assertion checks that `resume_url === 'https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf'` for `{}`, `{ lang: 'en' }` and `{ lang: 'ru' }`.

**Other MCP tests.** Update `test/mcp-parity.test.ts`, `test/mcp-size.test.ts`, `test/mcp-catalog.test.ts` and `test/mcp-catalog-bytes.test.ts` only where they pin the previous profile shape.

### 7. llms.txt

Insert after the Telegram row of `public/llms.txt`:

```
- [Download résumé (PDF)](https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf): One page, in English.
```

In `test/llms-txt.test.ts`, update the expected text and assert that this row equals `` `- [${ui.resumeLinkLabel.en}](https://dmitriimashkov.com${RESUME_PATH}): ${ui.resumeLinkNote.en}` ``.

### 8. check-dist

Add `checkResumePdf(allFiles)` to `scripts/check-dist.mjs` and call it from `run()`. It reports a problem when:

- any `.pdf` other than `dist/<RESUME_FILE>` exists;
- the file is missing;
- the file is larger than `MAX_RESUME_BYTES = 200 * 1024`;
- the file's first five bytes are not `%PDF-`.

The sitemap and indexing checks:

- `checkSitemap()` already fails on any unexpected sitemap URL. `@astrojs/sitemap` lists only Astro routes, so the PDF stays out of the sitemap without extra configuration.
- `test/check-dist.test.ts` gains fixture cases for each of the four problems.
- `test/nginx.test.ts` asserts that `nginx.conf` contains no `X-Robots-Tag` that applies to `.pdf`.
- `test/indexing.test.ts` asserts that `public/robots.txt` names no `.pdf` (R25).

### 9. Tests that read the PDF

**`test/support/pdf-text.ts`** is a dependency-free extractor. It never imports `pdfkit` or `fontkit`, so it is an independent check.

- Parsing:
  - It parses the file's indirect objects.
  - It inflates `/FlateDecode` streams with `node:zlib`'s `inflateSync`.
  - It reads each font's `/ToUnicode` CMap (`bfchar` and `bfrange`).
- Text extraction:
  - It walks each page's content stream, tracking `BT`/`ET`, `Tf`, `Tm`, `Td`/`TD`/`T*` and `cm`.
  - It decodes `Tj`/`TJ` hex strings through the active font's CMap.
- Output: `{ pages, info: { Title, Author }, lang, mediaBoxes, lines }`.
  - A line is the text of the runs that share a baseline on a page.
  - Lines are ordered top to bottom, then left to right.
  - Runs separated by a horizontal gap are joined with one space.
  - Info strings are decoded from PDFDocEncoding, or from UTF-16BE when they start with a BOM.

**`test/resume-pdf.test.ts`** runs after the build. It asserts:

- **File properties.**
  - The PDF has at most two pages, and every MediaBox is A4 within 0.01.
  - Its size is at most 204800 bytes, and it starts with `%PDF-`.
  - Title is `Dmitrii Mashkov — Résumé`, Author is `Dmitrii Mashkov`, and the catalog `/Lang` is `en`.
- **Data file copy.** `resume.json` equals the R11 copy, which the test restates literally. A change to the data file alone therefore cannot pass.
- **Expected sequence.** The test builds this from the sources:
  - the header fields;
  - the four `contactItems.en[].text`;
  - then each heading followed by its content, in R7 order: Summary from `aboutParagraphs.en`; Experience as years, employer, title per row; What I do as term, body per item; then Education, Certifications and Languages from `resume.json`.
- **Exact content and order.** All extracted lines are concatenated with whitespace removed. The result must equal the expected sequence concatenated with whitespace removed. A missing, altered, extra or reordered string fails this check, wherever pdfkit wrapped a line.
- **No foreign line.** Every extracted line, with whitespace collapsed, must be a substring of the expected sequence joined by single spaces. This catches inserted words that the whitespace-free check could hide.
- **Named failures.** Each source string is checked on its own, so a failure names the missing paragraph, item or line rather than only reporting a mismatch.

**`test/resume-leak.test.ts`** runs after the build. It scans every `dist/**/*.html` (which includes `mcp-app/view.html`, the ADRs and the journal), `dist/mcp-catalog.json`, `dist/llms.txt`, `worker/catalog.mjs` and `worker/generated/protocol.mjs`. In those files it asserts:

- no `/Libertex/`, `/Magnit/` or `/\bITM\b/`;
- none of the `resume.json` `education`, `certifications` or `languages` strings;
- no `experience[].employer` value other than `mctl.ai`, which the site already names.

The scan is an exported function, so a fixture test can prove that it fails.

**`test/resume-data.test.ts`** runs in `npm test` and checks the sources. It asserts:

- `resume.json` equals the R11 copy, with the U+2013 and U+2014 code points asserted explicitly.
- `ui.resumeLinkLabel` and `ui.resumeLinkNote` equal the R16 copy.
- No file under `src/pages`, `src/components`, `src/layouts`, `src/lib`, `src/mcp-app` or `worker/`, and not `scripts/build-mcp-catalog.mjs`, references `resume.json`.
- `package.json` pins `"pdfkit": "0.21.0"` exactly, in `devDependencies`.
- The lockfile entries of `node_modules/pdfkit` and its transitive dependencies carry no `optionalDependencies`, `os` or `cpu`.
- The `build` script runs `scripts/build-resume.mjs` after `astro build` and before the post-build tests.

### 10. ADR-0010 and journal

**`src/content/adr/0010-pdf-resume-with-pdfkit.md`.** Bilingual Nygard form with Drivers and Revisit criteria, in the frontmatter shape of 0007 and 0009.

- Context: a PDF generated at build time, the lockfile hazard, and that the builder image has no system fonts.
- Decision: pdfkit 0.21.0, pinned exactly, with the vendored Onest TTFs and an independent extractor in tests.
- Rejected options: those listed under Alternatives below.
- Revisit criteria:
  - pdfkit or its tree gains a native, optional or platform-gated dependency;
  - the résumé needs a layout pdfkit cannot do;
  - the PDF exceeds one page.
- It names no employer, certification or university.

**Journal entry.** This cycle's entry follows the shape of `2026-12-09-q35-…md`, with `issue: https://github.com/mctlhq/portfolio/issues/273` and `proposal_slug: issue-273-q36-a-downloadable-pdf-r-sum-generated-b`.

- Its bilingual `decided` text describes the downloadable PDF, the guards that keep its facts off the site, the `resume_url` field and the ADR-0007 clarification.
- It names no employer, certification, university or year of employment.

## Alternatives

1. **A hand-written PDF writer with no dependency.** It would embed the TTFs as `FontFile2` with `Identity-H`, compute widths from `hmtx`, write a ToUnicode CMap and break lines by hand. That is several hundred lines of font and layout code for the repository to own, and width measurement and line breaking are where it would most likely go wrong silently. The issue explicitly allows one pinned pure-JS dependency. Dropped.
2. **`pdf-lib` with `@pdf-lib/fontkit`.** Also pure JS, but it is two packages, has no text wrapping (the generator would need its own line breaker), and has had no release since 2021. Dropped.
3. **A headless browser printing an Astro résumé page.** The issue forbids headless browsers. It would also need a résumé page, which is out of scope, and an HTML page carrying employer names would break R14. Dropped.
4. **`pdfjs-dist` for text extraction in tests.** It is large, and recent versions declare a platform-gated optional `@napi-rs/canvas`, which is the lockfile hazard in `AGENTS.md`. Dropped in favour of the small extractor in `test/support/pdf-text.ts`.
5. **For the MCP conflict: put the URL in `contacts.items` as a fifth entry,** which validates against the 0.1.68 schema. Dropped because the issue asks for a new field `resume_url`, and `test/mcp-profile.test.ts` pins `contacts.items` to `ui.contactItems`.
6. **For the MCP conflict: from now on, emit every tool's output schema without `additionalProperties: false`.** This changes all tools' published schemas, which the issue puts out of scope ("Changes to the Worker other than the `resume_url` field"). It also does nothing for the 0.1.68 fixture, which stays strict. Recorded as a possible follow-up.

## Platform impact

**Migrations.** None. There is no database and no gitops change. The next release image carries the PDF under nginx's existing `location /`. The PDF ships through the normal release-please, tag and `release-deploy` path.

**Backward compatibility.**
- MCP: one output property is added to `portfolio_get_profile`.
  - The structural compatibility check (`compatProblems`) passes unchanged.
  - The result-validation step needs the R22 reading of ADR-0007.
  - Real effect on clients: a client that cached the 0.1.72 or earlier `tools/list` and enforces `additionalProperties: false` will reject profile results until it lists the tools again. A client that lists the tools again after the release is unaffected.
- The catalog content digest changes, as on any content release. The existing release-triggered workflow redeploys the Worker.

**Resources.**
- Build: one more step, expected to take under a second. `node_modules` gains pdfkit and its pure-JS tree.
- Image: one file of at most 200 KiB, expected around 50-80 KB.
- `dist/index.html`: about 300 bytes more.

**Risks and mitigations.**
- *Employer names leaking to a page, `llms.txt` or the MCP server.* `test/resume-leak.test.ts` scans every built HTML file, the catalog and the Worker's generated files. `test/resume-data.test.ts` forbids imports of `resume.json` outside the generator.
- *The journal entry or ADR naming an employer.* Both render as HTML, so the leak test catches it at build time.
- *Weakening the MCP compatibility gate.* The relaxation is limited to `additionalProperties`, on output only. New tests prove that removals, type changes and missing required properties still fail. The change is visible in the diff and in ADR-0007.
- *Lockfile pruning platforms.* pdfkit's tree has no platform packages, the lockfile is regenerated with `--package-lock-only`, and a test asserts that no entry is `os`/`cpu`-gated.
- *A missing glyph rendering as a blank box.* R6 fails the generator, and the extraction test would also see the mismatch.
- *Line wrapping at a hyphen.* The whitespace-free comparison is independent of where pdfkit breaks a line.
- *Overflow beyond two pages.* The generator fails, and the test asserts the page count.
- *The 40960-byte cap on `dist/index.html`.* check-dist measures it. If the cap is exceeded, the implementer stops and reports instead of raising it.
- *Determinism.* Dates come from `metrics.json`. pdfkit's file `/ID` is not asserted.
