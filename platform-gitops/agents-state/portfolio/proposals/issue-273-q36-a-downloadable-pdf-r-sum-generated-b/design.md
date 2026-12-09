# Design: issue-273-q36-a-downloadable-pdf-r-sum-generated-b

## Current state

- **Build pipeline** (`package.json`). `prebuild` runs `npm run vendor && npm run catalog && npm test`. `build` runs `astro build && node scripts/render-og.mjs && node --test test/approach-platform.test.ts test/home-profile.test.ts`. That last part is the existing place for tests that need `dist/`. `Dockerfile`'s builder stage (`node:26-alpine@sha256:c6ad9e…`) runs `npm run build && node scripts/check-dist.mjs`, and `.github/workflows/build.yml` runs `npm run build` and then `node scripts/check-links.mjs`.
- **Precedent for a build-time binary artifact.** `scripts/render-og.mjs` renders `public/og.svg` to `dist/og.png` after `astro build` with `@resvg/resvg-wasm`. Its header comment explains why only pure JS or WASM packages are acceptable (the lockfile hazard in `AGENTS.md`). It uses the build-only fonts `scripts/fonts/onest-latin-400-normal.ttf` and `scripts/fonts/onest-latin-700-normal.ttf` (about 32 KB each, committed). `scripts/vendor-assets.mjs` (`extractOnestTtfs()`) converts these from the SHA-256-verified `@fontsource/onest` tarball. They are never served. The fontsource "latin" subset covers U+0000-00FF and U+2000-206F, so it includes the en dash and em dash the copy uses.
- **Strings** (`src/i18n/ui.ts`):
  - `aboutParagraphs.en` is three paragraphs. They describe employers only anonymously ("a global retail-trading fintech", "a large retail chain").
  - `capabilityItems.en` is three `{ term, body }` entries.
  - `contactItems.en` is four `{ label, href, text }` entries.
  - `contactHeading` and `contactIntro` exist; no résumé string exists yet.
- **Home contact section** (`src/pages/index.astro`, lines 84-95): `<section id="contact" tabindex={contactFocusTabIndex}>` holds an `<h2>`, an intro `<p>` and `<ul class="contact-list">` with one `<li>` per contact item, rendered through `<Lang en ru>`.
  - `test/home.test.ts` and `scripts/check-dist.mjs` `checkHomePage()` assert this structure.
  - `check-dist` also enforces EN/RU span parity on every page and `MAX_INDEX_BYTES` (40960) on `dist/index.html`.
- **check-dist** (`scripts/check-dist.mjs`, `run()` at line 1284) walks `dist/`. It checks `.js` files (only `mcp-app/host.js` is allowed), `.html` files, the sitemap (`checkSitemap()` fails on any unexpected URL), `og.png` and the MCP catalog. Nothing currently mentions `.pdf`.
- **MCP** (ADR-0007):
  - `scripts/build-mcp-catalog.mjs` builds `catalog.profile` (lines 196-202: `about`, `capabilities`, `how_i_work`, `contacts`, `contact_note`) from `ui.ts`, and writes `public/mcp-catalog.json` and `worker/catalog.mjs`.
  - `worker/tools.mjs` `portfolio_get_profile.run` (around line 191) maps `catalog.profile` to the result.
  - `scripts/mcp-tool-schemas.mjs` (line 170) holds the tool's zod `outputSchema`.
  - `test/mcp-profile.test.ts` line 17 asserts the exact sorted key list of the profile.
  - `test/mcp-compat.test.ts` enforces the ADR-0007 compatibility rule against `test/fixtures/mcp-*/tools-list.json`. Recorded fixtures exist for 0.1.63, 0.1.67 and 0.1.68; `package.json` is at 0.1.71.
  - `scripts/record-mcp-fixtures.mjs --current` records `test/fixtures/mcp-<version>/` (`tools-list.json`, `catalog.json`, `tools-call.json`).
- **llms.txt.** `public/llms.txt` is a static file. `test/llms-txt.test.ts` holds its exact `EXPECTED` text and derives the `## Get in touch` rows from `ui.contactItems.en`.
- **nginx** (`nginx.conf`). `location /` serves any other file with `Cache-Control: no-cache` and no `X-Robots-Tag`. The stock MIME map serves `.pdf` as `application/pdf`.
- **Content conventions.** ADRs are bilingual Nygard files (`src/content/adr/0009-mcp-app-on-the-site.md` is the latest; the next number is 0010). Journal entries follow `src/content/journal/2026-12-09-q34-…md`. Both render as public HTML pages, so R24 keeps employer names out of them.
- **Dependency check.** `npm view pdfkit` shows version `0.21.0`, MIT, with dependencies `fflate`, `png-js`, `fontkit@^3`, `linebreak`, `@noble/hashes` and `@noble/ciphers`. `npm view fontkit` shows `3.0.0` with `dfa`, `brotli`, `fflate`, `restructure`, `unicode-trie` and `unicode-properties`. Neither declares `optionalDependencies`; all of these are pure JavaScript.
- **Prerequisite.** The latest commit is `29cdf96 Merge pull request #275 from mctlhq/fix/journal-close-272`, and the Q34 journal entry for #272 has `status: complete`. The issue's "run after #272 is closed" precondition is met.

Deployed state checked:

- `$MCTL_GITOPS_ROOT/services/labs/portfolio/values.yaml` shows tenant `labs` and service `portfolio`. Its `image.tag` is `"0.1.71"`, `service.containerPort` is 8080, and its ingress hosts are `labs-portfolio.mctl.ai` and `dmitriimashkov.com` (TLS for both). So the absolute URL `https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf` will be served by the same nginx container.
- I made no mctl MCP calls. The gitops file answered the only deployed-state question this design depends on, the public host. Runtime behaviour, such as whether the edge in front of the site rewrites `.pdf` responses, was not observed.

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

- The Info `Author` is `header.name`, so it is not stored twice. The summary, "What I do" and contacts are not copied into this file. The generator imports them from `src/i18n/ui.ts` (`aboutParagraphs.en`, `capabilityItems.en`, `contactItems.en`), so they cannot drift from the home page.
- The file lives in `src/data/`, but no `.astro`, `src/lib`, `worker/` or `scripts/build-mcp-catalog.mjs` code imports it. `test/resume-data.test.ts` asserts that with a source grep.

### 2. Shared path: `src/lib/resume.ts`

```ts
export const RESUME_FILE = 'dmitrii-mashkov-resume.pdf';
export const RESUME_PATH = `/${RESUME_FILE}`;
```

This module carries no résumé data, only the file name. `index.astro`, `scripts/build-mcp-catalog.mjs`, `scripts/build-resume.mjs` and `scripts/check-dist.mjs` import it; `check-dist` already imports `../src/lib/indexing.ts` the same way. This keeps the name in one place.

### 3. Generator: `scripts/build-resume.mjs`

- Runs after `astro build`. The `build` script becomes `astro build && node scripts/render-og.mjs && node scripts/build-resume.mjs && node --test test/approach-platform.test.ts test/home-profile.test.ts test/resume-pdf.test.ts test/resume-leak.test.ts`.
- Uses `pdfkit` (`new PDFDocument({ size: 'A4', margins: { top: 40, bottom: 40, left: 48, right: 48 }, lang: 'en', displayTitle: true, pdfVersion: '1.7', info: { Title, Author, CreationDate, ModDate }, autoFirstPage: true })`).
  - Registers the two Onest TTFs with `doc.registerFont('Onest', …400…)` and `doc.registerFont('Onest-Bold', …700…)`. Nothing uses the standard 14 fonts, so pdfkit never loads its bundled AFM Helvetica and no system font is involved.
  - Sets `CreationDate` and `ModDate` to `new Date(metrics.generated_at)` from `src/data/metrics.json`. This makes the output reproducible for a given snapshot, and no clock time is written.
- Before drawing, collects every string it will draw. For each code point it calls fontkit's `hasGlyphForCodePoint`, via `doc._font.font` or by opening the TTF with the `fontkit` that pdfkit depends on. If a glyph is missing, it throws `build-resume: no glyph for U+XXXX in "<string>"` (R6).
- **Layout.** One column, Onest. Every string is drawn with a single `doc.text()` call, so pdfkit wraps it inside the column. There is no `continued` chaining that could merge strings, and no hyphenation.
  - Header: name in Onest-Bold 20 pt, then role and location in Onest 11 pt on separate lines. Then the four `contactItems.en[i].text` strings in Onest 9 pt, each on its own line or laid out two per line at fixed x positions, each with `{ link: href }`.
  - Section heading: Onest-Bold 11 pt with a 6 pt gap above. A thin rule under it is a vector line, not text.
  - Summary: each paragraph in Onest 9.5 pt, with a 4 pt paragraph gap.
  - Experience: each row has the `years` at the left margin (fixed width 92 pt), the `employer` in Onest-Bold at x = left + 96, and the `title` on the next line at the same x. No separator glyphs.
  - What I do: `term` in Onest-Bold 9.5 pt, then `body` in Onest 9.5 pt.
  - Education, Certifications, Languages: one string per line in Onest 9.5 pt. There are no bullet characters; any list marker is a small vector circle, so it adds no text.
  - The target is one page. pdfkit adds a second page automatically if the text overflows, and R2 allows that. If a third page appears, the generator fails with `build-resume: N pages, at most 2 allowed`.
- Writes `dist/dmitrii-mashkov-resume.pdf` and fails if it is larger than 204800 bytes. Font subsetting through fontkit keeps the expected size in the tens of KB.

### 4. Home page link

In `src/pages/index.astro`, inside `<section id="contact">`, after `</ul>`:

```astro
<p class="resume-link">
  <a href={RESUME_PATH} download><Lang en={ui.resumeLinkLabel.en} ru={ui.resumeLinkLabel.ru} /></a>{' '}
  <Lang en={ui.resumeLinkNote.en} ru={ui.resumeLinkNote.ru} />
</p>
```

- This is plain HTML with no script, so it works with JavaScript disabled.
- It adds two `.l.en` / `.l.ru` pairs, which keeps the parity check balanced.
- If spacing needs it, the only allowed style is one rule in the existing page stylesheet. No new stylesheet is added.
- `scripts/check-links.mjs` resolves `/dmitrii-mashkov-resume.pdf` against the file in `dist/`, because the generator runs inside `npm run build`.

### 5. `src/i18n/ui.ts`

Add `resumeLinkLabel` and `resumeLinkNote` next to `contactItems`, with the exact EN/RU copy from requirements R16.

### 6. MCP

- **Record first** (R21): run `node scripts/record-mcp-fixtures.mjs --current` before any MCP change. This writes `test/fixtures/mcp-0.1.71/`, or whatever `package.json` says at implementation time.
- **`scripts/build-mcp-catalog.mjs`.** Add `resume_url: \`${SITE}${RESUME_PATH}\`` to the `profile` object. It reads no résumé data.
- **`worker/tools.mjs` `portfolio_get_profile.run`.** Add `resume_url: p.resume_url` to the returned object. Nothing else changes, including `DESCRIPTIONS`.
- **`scripts/mcp-tool-schemas.mjs`.** Add `resume_url: z.string()` to the profile `outputSchema`. Adding an output property is allowed by the ADR-0007 rule.
- **Regenerated files.** `npm run catalog` regenerates `public/mcp-catalog.json`, `worker/catalog.mjs` and `worker/generated/protocol.mjs`; commit them.
- **Tests.**
  - `test/mcp-profile.test.ts`: the sorted key list gains `resume_url`. A new assertion checks that `resume_url` equals `https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf` for `lang` absent, `en` and `ru`.
  - `test/mcp-parity.test.ts`, `test/mcp-size.test.ts` and `test/mcp-fixtures.test.ts`: update only where they pin the previous profile shape.

### 7. llms.txt

Insert after the Telegram row in `public/llms.txt`:

```
- [Download résumé (PDF)](https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf): One page, in English.
```

`test/llms-txt.test.ts`: update `EXPECTED`, and assert that the new row equals `` `- [${ui.resumeLinkLabel.en}](https://dmitriimashkov.com${RESUME_PATH}): ${ui.resumeLinkNote.en}` ``.

### 8. check-dist

Add `checkResumePdf(allFiles)` to `scripts/check-dist.mjs` and call it from `run()`. It reports a problem when:

- any `.pdf` other than `dist/<RESUME_FILE>` exists;
- the file is missing;
- the file is larger than `MAX_RESUME_BYTES = 204800`;
- the first five bytes are not `%PDF-`.

The existing `checkSitemap()` already fails on an unexpected sitemap URL. `@astrojs/sitemap` lists only Astro pages, so the PDF stays out without extra configuration. `test/check-dist.test.ts` gains fixture cases for "second pdf", "oversized pdf" and "missing pdf". `test/nginx.test.ts` gains an assertion that `nginx.conf` contains no `X-Robots-Tag`, and `test/indexing.test.ts` or `test/seo.test.ts` gains one that `public/robots.txt` names no `.pdf` (R23).

### 9. Tests that read the PDF

**`test/support/pdf-text.ts`** is a dependency-free extractor that never imports `pdfkit` or `fontkit`, so it is an independent check:

- Parses the objects of the file, inflates `/FlateDecode` streams with `node:zlib` `inflateSync`, and reads each font's `/ToUnicode` CMap (`bfchar` and `bfrange`).
- Walks each page's content stream to track `BT`/`ET`, `Tf`, `Tm`, `Td`/`TD`/`T*`, and decodes `Tj`/`TJ` hex strings through the active font's CMap.
- Returns `{ pages, info: { Title, Author, Lang }, mediaBoxes, lines }`. A line is the concatenated text of runs that share a baseline y on a page, ordered top-to-bottom and then left-to-right. Info strings are decoded from PDFDocEncoding or UTF-16BE with a BOM.

**`test/resume-pdf.test.ts`** (post-build):

- At most two pages, every MediaBox A4 (`[0 0 595.28 841.89]` within 0.01), size at most 204800 bytes, starts with `%PDF-`, Title `Dmitrii Mashkov — Résumé`, Author `Dmitrii Mashkov`, `/Lang (en)`.
- Builds the expected sequence from the sources: the `header` fields, the four `contactItems.en[].text`, then each heading followed by its content in the R7 order. Summary uses `aboutParagraphs.en`; Experience is years, employer, title per row; What I do is term, body per item; then the remaining lists from `resume.json`.
- Asserts that `resume.json` equals the R11 copy literally. The copy is restated in the test, so a change to the data file alone cannot pass.
- **Exact content and order.** The concatenation of all extracted lines with all whitespace removed SHALL equal the concatenation of the expected sequence with all whitespace removed. A missing, altered, extra or reordered string fails this check.
- **No merged or foreign line.** Every extracted line, with whitespace collapsed, SHALL be a substring of the expected sequence joined by single spaces. The extractor joins runs that share a baseline but are separated by a horizontal gap with one space, so the experience row (`2021 – present Libertex Group`) and two contacts on one line still match, because those strings are adjacent in the expected sequence. This catches inserted words that the whitespace-free comparison could hide.
- Each `aboutParagraphs.en` paragraph, `capabilityItems.en` term and body, `resume.json` line and contact text is reported by name when it is missing. The test names the first diverging index rather than just failing.

**`test/resume-leak.test.ts`** (post-build):

- For every `dist/**/*.html` (this includes `mcp-app/view.html`), `dist/mcp-catalog.json` and `dist/llms.txt`, asserts no match for `/Libertex/`, `/Magnit/` or `/\bITM\b/`.
- Asserts that the same files contain none of the `resume.json` `education`, `certifications` or `languages` strings, and no `experience[].employer` value other than `mctl.ai`, which the site already names.
- It also scans `public/mcp-catalog.json`, `worker/catalog.mjs` and the Worker's generated protocol, so a leak into the Worker bundle fails as well.

**`test/resume-data.test.ts`** (in `npm test`, source-level):

- `resume.json` equals the R11 copy, with the dash code points asserted explicitly.
- `ui.resumeLinkLabel` and `ui.resumeLinkNote` equal the R16 copy.
- No file under `src/pages`, `src/components`, `src/layouts`, `src/lib`, `src/mcp-app`, `worker/`, or `scripts/build-mcp-catalog.mjs` references `resume.json`.
- `package.json` pins `"pdfkit": "0.21.0"` exactly, in `devDependencies`.
- The `package-lock.json` entries for `pdfkit` and its transitive dependencies have no `optionalDependencies` and no `os` or `cpu` fields.
- The `build` script runs `scripts/build-resume.mjs` after `astro build` and before the post-build tests.
- `src/pages/index.astro` has exactly one `download` link to `RESUME_PATH`, inside `#contact`.

### 10. ADR-0010 and journal

- **`src/content/adr/0010-pdf-resume-with-pdfkit.md`**, bilingual Nygard form with Drivers and Revisit criteria. It records:
  - Context: a build-time PDF, the lockfile hazard, and that the image has no system fonts.
  - Decision: pdfkit 0.21.0, pinned exactly, with the vendored Onest TTFs.
  - Rejected options: see Alternatives.
  - Revisit criteria: pdfkit or fontkit gains a native or optional dependency; the résumé needs layout pdfkit cannot do; the PDF exceeds one page.
  - It names no employer.
- **Journal entry.** This cycle's entry in `src/content/journal/` follows the shape of `2026-12-09-q34-…md`. Its `decided` text describes the PDF and its guards without naming employers, certifications or the university.

## Alternatives

1. **Hand-written PDF writer with no dependency.** Write the PDF objects directly: embed the full TTFs as `FontFile2` with `Identity-H`, compute glyph widths from `hmtx`, write a ToUnicode CMap and do the line breaking by hand. This avoids adding a dependency, but it is several hundred lines of font and layout code that the repository would then own. Line breaking and width measurement are where it would most likely go wrong silently. The issue explicitly allows one pinned pure-JS dependency, and pdfkit's own tree is pure JS. Dropped.
2. **`pdf-lib` with `@pdf-lib/fontkit`.** This is also pure JS, but it is two packages rather than one, has no text wrapping (the generator would still need its own line breaker), and `pdf-lib` has had no release since 2021. Dropped.
3. **Headless browser printing of an Astro résumé page.** This uses Chromium or Playwright, which the issue forbids. It would also need a résumé page that the issue puts out of scope, and an HTML page carrying employer names would violate R14. Dropped.
4. **Text extraction in tests with `pdfjs-dist`.** This is a large dependency, and recent versions declare a platform-gated optional `@napi-rs/canvas`, which is exactly the lockfile hazard in `AGENTS.md`. The small extractor in `test/support/pdf-text.ts` handles the one producer this repository uses. Dropped.

## Platform impact

- **Migrations.** None. There is no database and no gitops change. The deployment path is unchanged: the next release image carries the PDF under nginx's existing `location /`.
- **Backward compatibility.**
  - MCP: one optional-in-practice output property is added to `portfolio_get_profile`. The ADR-0007 rule allows added output properties. `test/mcp-compat.test.ts` runs against the newly recorded fixture and all earlier ones.
  - `public/mcp-catalog.json` changes, so its content digest changes as on any content release. The Worker is redeployed by the existing release workflow.
- **Resources.**
  - Build: one more step of under a second. `node_modules` gains pdfkit and its pure-JS tree.
  - Image: one file of at most 200 KiB, expected to be about 50-80 KB.
  - Home page: about 300 bytes more in `dist/index.html`.
- **Risks and mitigations.**
  - *Employer names leaking to a page, `llms.txt` or the MCP server.* `test/resume-leak.test.ts` scans every built HTML file and the catalog. `test/resume-data.test.ts` forbids imports of `resume.json` outside the generator.
  - *The journal entry or ADR naming an employer.* These render as HTML pages, so the leak test catches it at build time.
  - *Lockfile pruning platforms.* pdfkit has no platform packages, the lockfile is regenerated with `--package-lock-only`, and the data test asserts there are no `os`/`cpu`-gated entries in its tree.
  - *Missing glyph rendering as a blank box.* R6 makes the generator fail. The extraction test would also see the mismatch.
  - *Text wrapping at a hyphen* (`high-availability`, `app-of-apps`). The whitespace-free comparison makes the content check independent of where pdfkit breaks a line.
  - *Overflow beyond two pages.* The generator fails, and `test/resume-pdf.test.ts` asserts the page count.
  - *The 40960-byte cap on `dist/index.html`.* `check-dist` measures it. If the link pushes the page over, the implementer stops and reports it; the cap is not raised in this cycle.
  - *Determinism.* `CreationDate` and `ModDate` come from `metrics.json`. pdfkit's random file `/ID` is not asserted by any test, so it does not matter.
