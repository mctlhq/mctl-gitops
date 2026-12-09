# Design: issue-273-q36-a-downloadable-pdf-r-sum-generated-b

## Current state

- **Build pipeline** (`package.json`): `prebuild` runs `npm run vendor`
  (`scripts/vendor-assets.mjs`), `npm run catalog`
  (`scripts/build-mcp-catalog.mjs`) and `npm test`; `build` is
  `astro build && node scripts/render-og.mjs && node --test
  test/approach-platform.test.ts test/home-profile.test.ts`. The `Dockerfile`
  builder (`node:26-alpine@sha256:c6ad...`, not `node:24-alpine` as the issue
  says) runs `npm run build && node scripts/check-dist.mjs && node
  scripts/csp-hash.mjs`. CI (`.github/workflows/build.yml`, `node-version: 26`)
  additionally runs `node scripts/check-links.mjs` and
  `node scripts/check-headers.mjs` against the container.
- **Fonts**: `scripts/vendor-assets.mjs` (`woffToTtf()`, `extractOnestTtfs()`)
  converts the WOFF1 Onest Latin 400/700 entries of the SHA-256-pinned
  `@fontsource/onest` tarball into `scripts/fonts/onest-latin-400-normal.ttf`
  and `onest-latin-700-normal.ttf` (32824 and 32940 bytes), committed and
  build-only (never under `public/`, see `.gitignore`).
  `scripts/render-og.mjs` already feeds these to `@resvg/resvg-wasm`. Both
  have a format-4 `cmap`, `unitsPerEm` 1000, and map U+2013, U+2014, U+2019
  and U+00E9 to real glyphs (checked with a throwaway reader of
  `head`/`hhea`/`hmtx`/`cmap`).
- **Strings**: `src/i18n/ui.ts` holds `heroName`
  (`{ en: 'Dmitrii Mashkov', ... }`), `aboutParagraphs` (3 paragraphs per
  language), `capabilityItems` (3 `{ term, body }` per language),
  `contactHeading`, `contactIntro` and `contactItems` (4
  `{ label, href, text }`). `test/ui.test.ts` enforces EN/RU parity of the
  dictionary.
- **Home page** `src/pages/index.astro`: `<section id="contact">` renders
  `contactHeading`, `contactIntro` and a `<ul class="contact-list">` of the
  four `contactItems` as `<Lang>` pairs. `scripts/check-dist.mjs` caps
  `dist/index.html` at `MAX_INDEX_BYTES` (40960) and checks `l en`/`l ru`
  parity on every page.
- **check-dist** (`scripts/check-dist.mjs`, `run()`): walks `dist/`, allows
  one `.js` (`mcp-app/host.js`), checks HTML pages, `checkSitemap()` (exact
  set of expected URLs derived independently; `@astrojs/sitemap` only lists
  pages, so a static file under `public/` or `dist/` never appears in it),
  `checkMcpCatalog()` (`dist/mcp-catalog.json` equals the Worker's bundled
  catalog, `dist/llms.txt` equals `public/llms.txt`). It has no `.pdf`
  handling today.
- **Link check** (`scripts/check-links.mjs`, `resolveInternal()`): resolves
  internal hrefs against files present under `dist/`, so a link to
  `/dmitrii-mashkov-resume.pdf` passes only if the file was built first.
- **nginx** (`nginx.conf`): the PDF would be served by `location /`
  (`Cache-Control: no-cache`, site security headers, nginx's default
  `mime.types` gives `application/pdf`). No `X-Robots-Tag` anywhere.
- **llms.txt** (`public/llms.txt`): `## Get in touch` section with the intro
  line and four `- [label](href): text` rows; `test/llms-txt.test.ts` checks
  those rows against `ui.contactItems.en` at fixed offsets from the heading.
- **MCP**: `scripts/build-mcp-catalog.mjs` builds `catalog.profile`
  (`about`, `capabilities`, `how_i_work`, `contacts`, `contact_note`);
  `worker/tools.mjs` `TOOLS.portfolio_get_profile.run` projects it per `lang`;
  `scripts/mcp-tool-schemas.mjs` declares the output schema with zod
  `z.object(...)`, emitted as JSON Schema with `additionalProperties: false`
  at every object level (confirmed in
  `test/fixtures/mcp-0.1.68/tools-list.json`). `test/mcp-profile.test.ts`
  asserts the exact key set of the result. `test/mcp-compat.test.ts` checks
  the current `tools/list` against each `test/fixtures/mcp-*/tools-list.json`
  via `test/support/mcp-compat.ts` `compatProblems()`, and validates every
  current result against each fixture's `outputSchema` with
  `@cfworker/json-schema`. Fixtures exist for 0.1.63, 0.1.67, 0.1.68; the
  package version is 0.1.72. Between 0.1.67 and 0.1.68 only a tool was added
  (`portfolio_get_profile`); no existing tool has gained an output property
  since the rule was written, so this cycle is the first to do so.
  `scripts/record-mcp-fixtures.mjs --current` records
  `test/fixtures/mcp-<version>/{tools-list,catalog,tools-call}.json`.
- **No leak today**: `grep -rl 'Libertex\|Magnit\|\bITM\b'` over the clone
  finds nothing.
- **Prerequisite**: mctlhq/portfolio#272 is CLOSED (`gh issue view 272`).

Deployed state checked:

- `$MCTL_GITOPS_ROOT/services/labs/portfolio/values.yaml`: tenant `labs`,
  service `portfolio`, `image.tag: "0.1.72"`, `service.containerPort: 8080`,
  ingress hosts `labs-portfolio.mctl.ai` and `dmitriimashkov.com`. The
  absolute URL `https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf` matches
  `SITE` in `scripts/build-mcp-catalog.mjs` and `site` in `astro.config.mjs`.
- mctl MCP tools were not called; the gitops values file was sufficient for
  the facts this design relies on (host, tag). Nothing about runtime
  behaviour is asserted beyond what the repository's nginx config defines.

## Proposed solution

### 1. Data: `src/data/resume.json`

English only, read by the generator and the tests, imported by no page:

```json
{
  "file": "dmitrii-mashkov-resume.pdf",
  "header": {
    "name": "Dmitrii Mashkov",
    "role": "Senior Platform Engineer",
    "location": "Podgorica, Montenegro"
  },
  "headings": {
    "summary": "Summary",
    "experience": "Experience",
    "capabilities": "What I do",
    "education": "Education",
    "certifications": "Certifications",
    "languages": "Languages"
  },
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

`–` is U+2013 and `—` is U+2014, exactly as in the issue's Copy section.
`src/data/` is not scanned by `scripts/check-no-metrics.mjs`
(`SCAN_DIRS = src/pages, src/components, src/layouts`), and the years are
copy, not metrics.

### 2. Generator: `scripts/build-resume-pdf.mjs` (zero dependencies)

A self-contained Node script using only `node:fs`, `node:path`, `node:url`
and `node:zlib`. It writes a PDF 1.7 file by hand. Structure:

- **Inputs**: `src/data/resume.json`; `src/i18n/ui.ts` loaded the same way
  `scripts/build-mcp-catalog.mjs` loads it (reuse its loader by importing the
  existing helper if it is exported, otherwise the same technique, so there is
  one way to read `ui.ts` from a script); the two TTFs in `scripts/fonts/`.
  It asserts `resume.header.name === ui.heroName.en`.
- **Font reader**: parses the TTF table directory, `head.unitsPerEm`,
  `hhea` (ascent, descent, numberOfHMetrics), `hmtx` advance widths,
  `cmap` format 4, `OS/2` (capHeight, weight) and `post` (italicAngle), and
  computes the bbox from `head`. Enough for widths and the font descriptor; no
  shaping or kerning (Latin text, kerning not required).
- **Fonts in the PDF**: each weight is a simple `/Subtype /TrueType` font with
  `/Encoding /WinAnsiEncoding`, `/FirstChar 32 /LastChar 255`, a `/Widths`
  array computed from `hmtx` via `cmap` for each WinAnsi code point, a
  `/FontDescriptor` (`/Flags 32`, bbox, ascent, descent, capHeight,
  `/StemV`), and the whole TTF as `/FontFile2` (FlateDecode, `/Length1`).
  `/BaseFont` is `/Onest-Regular` and `/Onest-Bold`. WinAnsi covers every
  character in the copy and the reused strings (Latin-1 plus U+2013, U+2014,
  U+2019). A character that is not in the WinAnsi table, or that maps to glyph
  0 in the font, throws (R5). No standard-14 font is ever referenced.
  Rationale for not subsetting: the two fonts compress to roughly 40 KB
  together, far under the 200 KiB cap, and subsetting is the part most likely
  to be wrong.
- **Layout**: A4 `[0 0 595.28 841.89]`. Starting parameters (tunable within
  the floors in requirements "Open questions"): margins 42 pt; name 20 pt
  bold; role and location 10 pt; section headings 10.5 pt bold with 10 pt of
  space above; body 9.5 pt, leading 12.5 pt; paragraph gap 4 pt. The header
  is two columns: name, role and location on the left; the four contact lines
  (`${label}: ${text}` from `ui.contactItems.en`) right-aligned on the right.
  Experience is one row per entry: years in a fixed left column (about
  80 pt), employer bold in the middle column, title right-aligned; a cell
  that is too wide wraps inside its column. "What I do" is each term (bold)
  on its own line followed by the body paragraph. Certifications, education
  and languages are one entry per line (wrapping if needed).
  Wrapping is greedy at single spaces only, measured with the font widths;
  no hyphenation, no justification, no word split.
  Each drawn line is exactly one `Tj` inside a `BT ... ET` with absolute
  `Tm`/`Td` positioning, in reading order of R6 (within a header or
  experience row: left cell lines, then middle, then right).
  The cursor is checked before each line: if the next baseline would fall
  below the bottom margin, the script throws
  `build-resume-pdf: content overflows the single A4 page by N pt` and exits
  non-zero (R3). There is never a second page object.
- **Contact link annotations** (optional, cheap): each header contact line
  gets a `/Link` annotation with `/A << /S /URI /URI (href) >>` over its
  bbox. Adds no drawn text.
- **Document**: catalog with `/Lang (en-GB)`, one `/Pages` with `/Count 1`,
  one `/Page`, content stream FlateDecode, info dictionary with
  `/Title (Dmitrii Mashkov)`, `/Author (Dmitrii Mashkov)`, `/Producer
  (portfolio build-resume-pdf)` and no `/CreationDate`, so the output is
  byte-reproducible for a given input. Correct xref table and trailer with
  `/Info` and `/Root`.
- **Output**: `dist/dmitrii-mashkov-resume.pdf`. The script throws if the
  result exceeds 204800 bytes, and prints the byte size and the remaining
  vertical space on success.
- **Wiring**: `package.json` `build` becomes
  `astro build && node scripts/render-og.mjs && node scripts/build-resume-pdf.mjs && node --test test/approach-platform.test.ts test/home-profile.test.ts test/resume-pdf.test.ts test/resume-leak.test.ts`.
  The generator runs before `scripts/check-dist.mjs` and
  `scripts/check-links.mjs` in both the `Dockerfile` and CI, so the link
  target exists when they run. No `Dockerfile` or workflow change is needed.

Why the generator writes to `dist/` rather than `public/`: the file is a build
artefact like `dist/og.png` (`scripts/render-og.mjs`), not a committed asset,
and keeping it out of `public/` avoids a stale committed PDF.

### 3. Home page link

`src/i18n/ui.ts` gains, next to the contact keys:

```ts
resumeLinkLabel: { en: 'Download résumé (PDF)', ru: 'Скачать резюме (PDF)' },
resumeLinkNote: { en: 'One page, in English.', ru: 'Одна страница, на английском.' },
```

`src/pages/index.astro`, inside `<section id="contact">` after the
`contact-list` `<ul>`:

```astro
<p class="resume-link">
  <a href="/dmitrii-mashkov-resume.pdf" download>
    <Lang en={ui.resumeLinkLabel.en} ru={ui.resumeLinkLabel.ru} />
  </a>{' '}
  <Lang en={ui.resumeLinkNote.en} ru={ui.resumeLinkNote.ru} />
</p>
```

The href is root-relative and identical in both languages; the file name may
be taken from `resume.json`'s `file` only through a tiny exported constant if
importing the JSON into the page would bundle the employer names. Simplest and
safe: hard-code the path string in the page and assert in a test that it
equals `/${resume.file}`. No inline script, no new CSS required (an existing
paragraph style is enough; if a class needs a rule it goes in
`src/styles/site.css`, which `vendor-assets.mjs` hashes). The addition is
about 300 bytes to `dist/index.html`, well inside the 40960-byte cap; check
`l en`/`l ru` parity stays equal (two pairs added).

### 4. llms.txt

In `public/llms.txt`, after the Telegram row of `## Get in touch`:

```
- [Download résumé (PDF)](https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf): One page, in English.
```

`test/llms-txt.test.ts` keeps its four-row check and adds one assertion that
the next line is exactly this, built from `ui.resumeLinkLabel.en`,
`ui.resumeLinkNote.en` and the site origin.

### 5. MCP `resume_url`

- `scripts/build-mcp-catalog.mjs`: `profile.resume_url =
  \`${SITE}/dmitrii-mashkov-resume.pdf\`` (the file name read from
  `resume.json`'s `file` key only, never anything else from that file, or a
  shared constant).
- `worker/tools.mjs` `portfolio_get_profile.run`: add
  `resume_url: p.resume_url` to the returned object. Description text may
  mention the résumé URL; no other Worker change.
- `scripts/mcp-tool-schemas.mjs`: add `resume_url: z.string()` to the
  `portfolio_get_profile` output schema (required, since it is always
  returned).
- **Compatibility (ADR-0007)**, in this order: first run
  `node scripts/record-mcp-fixtures.mjs --current` on the unchanged tree to
  record `test/fixtures/mcp-0.1.72/` (or whatever `package.json` says at
  implementation time); then make the changes above.
  Because every recorded output schema has `additionalProperties: false`, the
  validation half of `test/mcp-compat.test.ts` would reject the added field
  even though ADR-0007 explicitly permits added output properties. Fix the
  test to match the rule: before building the `Validator` for a fixture's
  `outputSchema`, deep-clone it and delete `additionalProperties` where it is
  `false` on object schemas. Removed or retyped properties and missing
  required properties still fail, as do `compatProblems()` findings. Add a
  unit case to the existing synthetic checks in `test/mcp-compat.test.ts`
  showing an added output property is accepted and a removed one rejected.
  (`test/support/mcp-compat.ts` `compatProblems()` already treats additions as
  compatible.)
- `test/mcp-profile.test.ts`: the expected key set gains `resume_url`, and
  the value is asserted equal to the absolute URL for `lang` undefined, `en`,
  `ru`.

### 6. Gates

- `scripts/check-dist.mjs`: new `checkPdfFiles(allFiles)` called from
  `run()`: every file ending `.pdf` (case-insensitive) other than
  `dist/dmitrii-mashkov-resume.pdf` is a problem; that file missing is a
  problem; its size over `MAX_RESUME_PDF_BYTES = 204800` is a problem; its
  first bytes must be `%PDF-`. `checkSitemap()` already rejects any
  unexpected URL, so a PDF in the sitemap fails without new code; add an
  explicit assertion anyway that no `<loc>` ends in `.pdf`. Also assert
  neither `nginx.conf` nor `security-headers*.conf` contains
  `X-Robots-Tag` (R20). Update the module header comment and the OK message.
  `test/check-dist.test.ts` gets cases for a stray `.pdf`, a missing résumé
  and an oversized résumé, following its existing fixture approach.
- `scripts/check-links.mjs` needs no change: `resolveInternal()` resolves the
  href to the built file.

### 7. Tests

- `test/resume-data.test.ts` (pre-build, added to `npm test`): pins
  `src/data/resume.json` to the literal Copy of the issue (the expected
  object written out in the test, character for character, including
  U+2013/U+2014), checks `header.name === ui.heroName.en`, checks the two new
  `ui` keys' literal EN and RU values, and checks that the `#contact` link
  href in `src/pages/index.astro` equals `/${resume.file}`. Also asserts that
  no file under `src/pages`, `src/components`, `src/layouts`, `src/lib`,
  `worker/` or `scripts/` other than `scripts/build-resume-pdf.mjs` and
  `scripts/build-mcp-catalog.mjs` references `resume.json`.
- `test/support/pdf-text.ts`: an independent minimal reader (does not import
  the generator): finds indirect objects, inflates FlateDecode streams with
  `node:zlib`, tokenises the content stream, returns each `Tj` string operand
  in order, decoded from WinAnsi (own table for 0x80-0x9F) with PDF
  literal-string escapes handled. Also exposes page count (`/Type /Page`
  objects), MediaBox, the Info dictionary and the font `/BaseFont` and
  `/FontFile2` presence.
- `test/resume-pdf.test.ts` (post-build): file exists, at most 204800
  bytes, exactly one page, MediaBox A4, `/Title` and `/Author` present and
  non-empty, every font is `/Onest-*` with an embedded `/FontFile2`, no
  standard-14 font name. Then the text check (R11): build the expected unit
  sequence (header name, role, location, four `label: text`, `Summary`, three
  paragraphs, `Experience`, per row years/employer/title, `What I do`, per item
  term/body, `Education`, its line, `Certifications`, seven lines,
  `Languages`, two lines) from `resume.json` and `ui.ts`; consume the
  extracted lines greedily, joining consecutive lines with one space until
  they equal the unit; fail on any mismatch, on a unit not completed, or on
  leftover lines. This proves nothing is missing, altered, reordered or
  added.
- `test/resume-leak.test.ts` (post-build): reads every `dist/**/*.html`,
  `dist/mcp-catalog.json` and `dist/llms.txt` and fails if any contains
  `Libertex`, `Magnit`, or `ITM` as a word (`/\bITM\b/`, so a substring of
  another word does not trip it); also fails if any education,
  certification or language string of `resume.json`, or any experience
  `years` value paired with its employer (for example `2021 – present`),
  appears there. Experience strings that legitimately occur on the site
  (`mctl.ai`, `Software Engineer`) are not banned on their own.
- Existing tests touched: `test/llms-txt.test.ts`, `test/mcp-profile.test.ts`,
  `test/mcp-compat.test.ts`, `test/check-dist.test.ts`, `test/home.test.ts`
  (the link, its `download` attribute and the two `<Lang>` pairs in
  `#contact`), and whatever byte/digest expectations
  (`test/mcp-catalog-bytes.test.ts`, `test/mcp-size.test.ts`) follow from the
  catalog change.

### 8. Journal

`src/content/journal/<date>-q36-...md` for this cycle, `visibility: public`,
in the existing frontmatter format. Its `decided` text describes the
downloadable résumé without naming employers or listing the résumé facts (the
leak test scans built pages, which include the colophon). No ADR: no
dependency is added.

## Alternatives

1. **pdf-lib + @pdf-lib/fontkit** (pure JS). Mature API, handles TrueType
   embedding and subsetting. Dropped: two packages, not one; pdf-lib's last
   release is 1.17.1 from 2021 (unmaintained); it brings an ADR and lockfile
   surface for roughly 300 lines of code we can own. It also does not help
   with text extraction for the test.
2. **Headless browser or `pdfkit` / native renderers** (Puppeteer,
   Playwright, wkhtmltopdf, `canvas`). Excluded by the issue: headless
   browsers and native or platform-gated packages are forbidden, and pdfkit's
   font stack pulls in more than needed. `pdfjs-dist` for extraction in tests
   was also dropped: recent versions declare a native `@napi-rs/canvas`
   optional dependency, the exact lockfile hazard `AGENTS.md` warns about.
3. **CID font (`Type0`, `Identity-H`) with a `ToUnicode` CMap and
   subsetting.** Supports any Unicode, but needs a CMap writer and glyph
   subsetting, and a more complex extractor in the test. Every character in
   scope is in WinAnsi, so the simple TrueType font is sufficient; R5 makes
   the build fail loudly if that ever stops being true.
4. **Committing a hand-made PDF under `public/`.** Fails the "cannot drift"
   goal and the "generated by the build" requirement.

## Platform impact

- **Migrations**: none. No runtime, gitops or Worker deployment change
  beyond the existing release flow; the Worker picks up `resume_url` from
  the regenerated catalog in the usual release-triggered workflow.
- **Backward compatibility**: MCP clients get one new output field; no field
  removed or retyped. The compat test change aligns it with ADR-0007's
  written rule (additions allowed) and keeps every other check.
- **Resources**: image grows by the PDF (estimated 45-70 KB). Build time
  grows by well under a second. `dist/index.html` grows by about 300 bytes.
- **Risks and mitigations**:
  - Content overflows A4: build fails (R3) instead of shipping a bad file;
    tuning floors are stated in requirements. Estimate from Onest metrics:
    about 24 wrapped body lines for summary plus capabilities at 9.5 pt, about
    56 lines total, against about 760 pt of usable height at 12.5 pt leading.
  - Malformed PDF (bad xref offsets) that some viewers repair silently: the
    generator computes offsets from the bytes it writes; the test reader
    resolves objects via the xref table, not by scanning, so wrong offsets
    fail the test. The reviewer opens the file in a viewer (reviewer step,
    not an acceptance criterion).
  - Employer names leaking via the catalog, the journal or Astro bundling the
    JSON: only two scripts may reference `resume.json` (pre-build test), and
    the post-build leak test scans the actual outputs.
  - Loosening the compat validation hides a real break: only
    `additionalProperties: false` is dropped, and only on the recorded
    fixture schemas; `compatProblems()` and required-field validation are
    unchanged, and a synthetic test proves a removed property still fails.
