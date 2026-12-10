# Design: issue-281-q36-a-one-page-pdf-r-sum-generated-by-th

## Current state

- **Build chain** (`package.json`). The scripts run in this order:
  - `prebuild` is `npm run vendor && npm run catalog && npm test`.
  - `build` is
    `astro build && node scripts/render-og.mjs && node --test test/approach-platform.test.ts test/home-profile.test.ts`.
    Post-build tests that need `dist/` are listed there and skip when `dist/`
    is absent (see the `skip` constant in `test/home-profile.test.ts`).
  - The `Dockerfile` builder stage
    (`node:26-alpine@sha256:c6ad9e9c1d80f6eb607c26b4b0a132ff7a2344fad1c78ea3baa2a7d4c8de6d94`)
    then runs `npm ci`, `npm run build` and `node scripts/check-dist.mjs`.
- **Precedent for a build-time binary.** `scripts/render-og.mjs` renders
  `dist/og.png` after `astro build` with a pure-WASM renderer. It chose that
  renderer explicitly to avoid platform-gated optional dependencies (the
  AGENTS.md lockfile hazard). It uses the build-only Onest TTFs under
  `scripts/fonts/`: `onest-latin-400-normal.ttf` (32824 bytes) and
  `onest-latin-700-normal.ttf` (32940 bytes). `scripts/vendor-assets.mjs`
  derives them from the pinned `@fontsource/onest` tarball, and they are
  committed (see `.gitignore`).
- **Glyph coverage, checked.** I parsed the format-4 cmap of both TTFs. Both
  map U+2014 `—`, U+2013 `–`, `@`, `é` and the rest of Latin-1, so every
  character in the issue's Copy and in the `ui.ts` strings below has a glyph.
- **Copy sources.** `src/i18n/ui.ts` exports `ui` with:
  - `aboutParagraphs.en`: three strings;
  - `capabilityItems.en`: three `{ term, body }` entries;
  - `contactItems.en`: four `{ label, href, text }` entries. The fourth `text`
    is `Dmitrii Mashkov on Telegram — @MashkovD`.

  `scripts/build-mcp-catalog.mjs` already imports this TypeScript module from
  a `.mjs` script with
  `await import(pathToFileURL(path.join(root, 'src/i18n/ui.ts')).href)`,
  using Node's built-in type stripping. The new script reuses that pattern.
- **Data files.** `src/data/` holds `assets.json`, `metrics.json`,
  `platform.json` and `stack-evidence.json`. Nothing globs `src/data/`:
  `scripts/build-mcp-catalog.mjs` reads `metrics.json` and `platform.json` by
  name, and `scripts/check-no-metrics.mjs` scans only `src/pages`,
  `src/components`, `src/layouts` and `src/content/projects`. So a new
  `src/data/resume.json` reaches no page unless something imports it.
- **`scripts/check-dist.mjs`.**
  - It has no entry guard; it runs `await main()` at module scope.
  - `run()` walks `dist/` once (`walk(DIST_DIR)`) and accumulates `problems`,
    each printed with a `check-dist: ` prefix. Its checks include
    `checkJsFile`, `checkSitemap` and `checkOgPngDimensions`.
  - `test/check-dist.test.ts` drives the script by copying it into a
    temporary dist-shaped fixture. It asserts specific stderr messages and
    never a zero exit, so a new problem message does not break the existing
    cases.
- **Sitemap.** `astro.config.mjs` uses `@astrojs/sitemap`, which lists only
  Astro routes. A file Astro does not route never appears there.
- **Serving.** In `nginx.conf`, `location /` serves any file under the web
  root with `security-headers.conf`. That header set has no `X-Robots-Tag`;
  `scripts/check-headers.mjs` expects `noindex` only for
  `/mcp-app/view.html`. A PDF at the root is therefore served by nginx's
  default `application/pdf` type with no `noindex`.
- **ADRs and journal.**
  - ADRs live in `src/content/adr/0001…0009`. Each is bilingual, with
    `## <span class="l en">…</span><span class="l ru">…</span>` headings for
    Context, Decision, Consequences, Drivers and Revisit criteria (see
    `0009-mcp-app-on-the-site.md`). `src/lib/adr.ts` `checkAdrBodies`
    validates the bodies, and the frontmatter `id` must match the four-digit
    filename prefix.
  - Journal entries follow `docs/journal.md`: a new cycle writes
    `status: in_progress` without release evidence. Recent entries
    (`2026-12-09-q35-…md`) carry `service`, `issue`, `proposal_slug`,
    `status`, `visibility`, `indexing: noindex`, `title{en,ru}`, `seoTitle`,
    `decided{en,ru}`, `issue_opened_at` and `interventions`.
- **pdfkit closure, checked against the npm registry on 2026-12-09.**
  - `pdfkit@0.21.0` depends on `fflate`, `png-js@^3`, `fontkit@^3`,
    `linebreak@^2`, `@noble/hashes@^2` and `@noble/ciphers@^2`.
  - `fontkit@3.0.0` depends on `dfa`, `brotli`, `fflate`, `restructure`,
    `unicode-trie` and `unicode-properties`.
  - `linebreak`, `unicode-properties` and `png-js` depend only on
    `unicode-trie`/`fflate`.
  - None of these declares `optionalDependencies`, `os` or `cpu`. All are
    plain JavaScript.

Deployed state checked:

- `$MCTL_GITOPS_ROOT/services/labs/portfolio/values.yaml`:
  - tenant `labs`, image `ghcr.io/mctlhq/portfolio:0.1.72` pinned by digest;
  - `service.port: 80`, `containerPort: 8080`;
  - ingress hosts `labs-portfolio.mctl.ai` and `dmitriimashkov.com`.

  This change adds one static file to the image and changes no deployed
  configuration.
- `gh issue view 281 -R mctlhq/portfolio --json createdAt`: `2026-12-09T22:11:03Z`
  (used for the journal entry's `issue_opened_at`).
- `npm view pdfkit` and its dependencies: see the closure above.
- No mctl MCP tool was called. The gitops values were enough for a change that
  touches no runtime configuration.

## Proposed solution

### 1. `src/data/resume.json` (new)

All drawn text that does not come from `ui.ts`, character for character from
the issue's Copy:

```json
{
  "name": "Dmitrii Mashkov",
  "role": "Senior Platform Engineer",
  "location": "Podgorica, Montenegro",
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
  ],
  "metadata": { "title": "Dmitrii Mashkov — Résumé", "author": "Dmitrii Mashkov" }
}
```

`–` is U+2013 and `—` is U+2014. Write them as the literal characters, not as
`\u` escapes, so a grep of the file finds them as written.

### 2. `scripts/render-resume.mjs` (new), wired into `build`

`build` becomes:

```
astro build && node scripts/render-og.mjs && node scripts/render-resume.mjs && node --test test/approach-platform.test.ts test/home-profile.test.ts test/resume-pdf.test.ts test/resume-leak.test.ts
```

The script:

1. Reads `src/data/resume.json` and imports `ui` from `src/i18n/ui.ts`, using
   the same `pathToFileURL` pattern as `scripts/build-mcp-catalog.mjs`. It
   fails with a clear message if either TTF under `scripts/fonts/` is
   missing or empty, as `render-og.mjs` does.
2. Creates the document:

   ```js
   new PDFDocument({
     size: 'A4',
     margins: { top: 36, bottom: 36, left: 40, right: 40 },
     font: REGULAR,
     info: { Title, Author },
     lang: 'en',
     displayTitle: true,
     bufferPages: true,
     compress: true,
   })
   ```

   - `font: REGULAR`, the path to the 400 TTF, is essential. pdfkit's default
     font is `'Helvetica'`, which would add a standard-14 font resource to the
     file even when unused.
   - It registers the two faces with `doc.registerFont('regular', …)` and
     `doc.registerFont('bold', …)`.
   - pdfkit embeds a TTF as a `CIDFontType2` subset with a `FontFile2`
     stream and a `ToUnicode` CMap. That is the criterion, with no extra
     code.
3. Adds `doc.on('pageAdded', …)` right after construction; the first page
   already exists. Any automatic page break while drawing sets
   `overflow = true`.
4. Draws, in this exact call order, so the content-stream order is the
   reading order:
   - **Header:**
     - `name` in bold at 20 pt;
     - `role` and `location` in regular at 10.5 pt, either on one line as two
       separate `text()` calls placed apart, or on two lines. No separator
       character.
     - The four `contactItems.en[i].text` in regular at 9 pt, each drawn with
       `doc.text(text, x, y, { link: href, continued: false })`, laid out as
       separate runs with horizontal gaps or a 2x2 grid. Again no separator.

     Colour and underline styling are free; a `·` or `|` is not.
   - **Headings:** bold at 11 pt, with a thin vector rule underneath
     (`moveTo/lineTo/stroke`). Vector shapes are allowed because they draw no
     text.
   - **Summary:** each `aboutParagraphs.en[i]` as its own `text()` paragraph,
     regular at 9 pt, `lineGap` about 1.6 pt, width the full content width.
   - **Experience:** one line per row. Draw `years` (regular, fixed 80 pt
     column), then `employer` (bold), then `title` (regular, right part or
     after the employer), each as a separate positioned `text()` call in that
     order.
   - **What I do:** for each item, `term` in bold at 9 pt, then `body` in
     regular at 9 pt as a paragraph.
   - **Education, Certifications, Languages:** one `text()` per string,
     regular at 9 pt. Certifications may be laid out in two columns, drawn row
     by row in reading order (left item before right item). No bullet glyphs:
     if a marker is wanted, use `doc.circle(...).fill()`.
5. Calls `doc.end()` and collects the output chunks into one `Buffer` in
   memory.
6. If `overflow` is true or `doc.bufferedPageRange().count !== 1`, it does
   the following and writes nothing:
   - removes `dist/dmitrii-mashkov-resume.pdf` if it exists
     (`rm(..., { force: true })`);
   - prints `render-resume: content does not fit on one A4 page`;
   - sets `process.exitCode = 1`.

   Otherwise it writes the buffer to `dist/dmitrii-mashkov-resume.pdf`.

**Fit estimate.**
- Usable height is 841.89 − 72 = 769.89 pt; usable width is 515.28 pt.
- At 9 pt Onest (about 4.6 pt per average glyph), about 110 characters fit on
  a line.
- Summary and capability prose is about 2050 characters, so roughly 26 lines
  including paragraph ends, at about 12.4 pt each: about 325 pt.
- The other content: header about 60 pt; six headings with rules and spacing
  about 6 × 22 = 132 pt; 3 capability terms about 36 pt; experience 4 lines,
  certifications 7 lines, languages 2 lines and education 1 line, together
  14 × 12.4 ≈ 174 pt.
- Total: about 727 pt, so it should fit with some margin.

**Type-scale floor.** The implementer may tune type sizes and spacing only
down to this floor: body text at least 8.5 pt, headings at least 10 pt,
margins at least 28 pt. It never touches the copy. If it still overflows at
the floor, the build fails as designed and the implementer stops and reports
(AC1). Cut options for the owner then: put certifications in two columns
(already allowed), or drop the role and location onto the name line.

### 3. `scripts/check-dist.mjs`: new `checkResumePdf(allFiles)`

Called from `run()` next to `checkOgPngDimensions()`. Using the existing
`allFiles` walk, it reports these problems:

- each `.pdf` under `dist/` whose relative path is not
  `dmitrii-mashkov-resume.pdf`:
  `dist/<rel> is a PDF other than dist/dmitrii-mashkov-resume.pdf`;
- `dist/dmitrii-mashkov-resume.pdf does not exist` when it is absent;
- `dist/dmitrii-mashkov-resume.pdf is <n> bytes, over 204800` when it is too
  large;
- `dist/dmitrii-mashkov-resume.pdf does not start with %PDF-`;
- a sitemap that names it: for each `dist/sitemap*.xml`, if it contains
  `dmitrii-mashkov-resume.pdf`, report
  `dist/<sitemap> lists dist/dmitrii-mashkov-resume.pdf`.

Update the header comment block with one paragraph, in the same style as the
others, naming issue #281.

### 4. Tests

- **`test/resume-pdf.test.ts`** (post-build; skips when
  `dist/dmitrii-mashkov-resume.pdf` is absent; listed in `build`). It
  contains a small PDF reader that imports only `node:zlib`, `node:fs` and
  `node:path`, and never `pdfkit` or `fontkit`. The reader:
  - splits the file into indirect objects (`N 0 obj … endobj`) and inflates
    each `/FlateDecode` stream with `zlib.inflateSync`;
  - parses each font's `/ToUnicode` CMap, both `beginbfchar` and
    `beginbfrange`. pdfkit writes ranges in the array form
    `<lo> <hi> [<u1> <u2> …]`, and the reader handles the array form as
    well as the incrementing form. It produces a map from the hex code to the
    Unicode string, per font resource name.
  - walks the page's content stream. It tracks `Tf` to know the current font
    and decodes the hex strings of `Tj` and `TJ` through that font's map.
    Numbers inside `TJ` arrays are kerning, not text. Each `BT … ET` / `Tj` /
    `TJ` run becomes one extracted run, in stream order.

  Assertions:
  - The page count is 1 (`/Type /Pages … /Count 1` and exactly one
    `/Type /Page`). The MediaBox is `[0 0 595.28 841.89]`.
  - The Info dictionary's `/Title` decodes to `Dmitrii Mashkov — Résumé` and
    `/Author` to `Dmitrii Mashkov`. pdfkit writes non-ASCII info strings as
    UTF-16BE with a BOM, as a hex or literal string, so the reader decodes
    both forms.
  - Text. Build the expected sequence:

    ```
    name, role, location, contactItems.en[*].text,
    headings.summary, aboutParagraphs.en[*],
    headings.experience, for each row: years, employer, title,
    headings.capabilities, for each item: term, body,
    headings.education, education[*],
    headings.certifications, certifications[*],
    headings.languages, languages[*]
    ```

    Here `ui` is imported from `src/i18n/ui.ts` and the rest is read from
    `src/data/resume.json`. Then assert that the concatenation of all
    extracted runs equals the concatenation of the expected sequence, after
    removing whitespace from both. Whitespace is removed because pdfkit's
    line wrapper drops the space at each line break and may break after a
    hyphen. No fact in the copy is carried by whitespace alone. This one
    equality covers "missing", "altered", "out of order" and "text in neither
    source".

    On failure, report the first expected item that does not match at its
    position: walk the expected list with a cursor into the extracted string.
  - Every font is an embedded subset: each `/BaseFont` matches
    `/^\/[A-Z]{6}\+/`, each font descriptor has `/FontFile2`, each Type0 font
    has `/ToUnicode`, and the file contains no `/Type1` font and no
    `/BaseFont /Helvetica`.
  - The link annotations: exactly four `/Subtype /Link` annotations whose
    `/URI` values equal `contactItems.en[*].href`, in order.
  - The file size is at most 204800 bytes.
- **`test/resume-leak.test.ts`** (post-build; skips when `dist/` is absent;
  listed in `build`). It walks `dist/**/*.html` and reads
  `dist/mcp-catalog.json` and `dist/llms.txt`. For each, it asserts no match
  of `/Libertex/`, `/Magnit/` or `/\bITM\b/`, naming the file and the term.
  It also asserts that the three non-HTML files exist, so a missing file
  cannot pass silently.
- **`test/resume-source.test.ts`** (source-level; added to `npm test`).
  - Lockfile closure: read `package-lock.json`. Starting from
    `packages["node_modules/pdfkit"]`, follow every name in `dependencies`
    and `peerDependencies`, resolving each name the way Node does
    (`node_modules/pdfkit/node_modules/<n>`, then `node_modules/<n>`). For
    every entry in the closure, assert it has no `os`, no `cpu` and no
    non-empty `optionalDependencies`. Also assert that
    `package.json devDependencies.pdfkit === '0.21.0'`, an exact pin with no
    range operator, and that the closure is not empty.
  - Readers: walk `src/`, `scripts/` and `worker/` (excluding
    `worker/generated/` and `node_modules`). Assert that the only file whose
    text contains `resume.json` is `scripts/render-resume.mjs`. `test/` is
    allowed by construction because it is not scanned.
- **`test/check-dist.test.ts`**: add one case to the existing fixture
  harness. Write `dist/stray.pdf`, and a `dist/dmitrii-mashkov-resume.pdf` of
  204801 bytes starting with `%PDF-`. Assert stderr matches both the
  "PDF other than" problem and the "over 204800" problem. Add a second
  assertion on the existing default fixture, which has no PDF: stderr
  matches `dmitrii-mashkov-resume.pdf does not exist`.

### 5. ADR-0010 (new): `src/content/adr/0010-pdfkit-for-the-resume-pdf.md`

The ADR must name no employer, certification or university.

Frontmatter:

```yaml
---
id: 10
title:
  en: "pdfkit writes the résumé PDF at build time"
  ru: "PDF-резюме пишет pdfkit при сборке"
seoTitle: "ADR-0010: pdfkit writes the résumé PDF — Dmitrii Mashkov"
status: accepted
date: '<UTC date of the implementation run, YYYY-MM-DD>'
visibility: public
---
```

Body, with the same heading markup as ADR-0009. Each section is a
`<div class="l en">` and a `<div class="l ru" lang="ru">` pair.

- **Context / Контекст**
  - EN: The site gains a one-page résumé, `/dmitrii-mashkov-resume.pdf`, written by the build from data in the repository so it cannot drift from the pages. The file is read by applicant tracking systems, so its text must extract correctly in software this repository does not own. The build runs on the pinned Node.js Alpine image with no system fonts and no browser, and the lockfile must install on every platform, which rules out packages that ship native bindings as optional dependencies.
  - RU: На сайте появляется резюме на одну страницу, `/dmitrii-mashkov-resume.pdf`. Его пишет сборка из данных в репозитории, поэтому оно не может разойтись со страницами. Файл читают системы отбора кандидатов, и текст из него должен правильно извлекаться программами, которые этот репозиторий не контролирует. Сборка идёт на закреплённом образе Node.js на Alpine без системных шрифтов и без браузера, а lock-файл должен устанавливаться на любой платформе. Это исключает пакеты, которые поставляют нативные модули как необязательные зависимости.
- **Decision / Решение**
  - EN: The PDF is written by `pdfkit`, pinned to an exact version in `devDependencies`. Text is set only in subsets of the Onest TTFs the build already vendors, embedded with a ToUnicode map, and the default standard font is never loaded. A hand-written PDF writer was rejected: text extraction in third-party systems must not depend on code this repository owns. A headless browser was rejected because it needs a browser binary and system fonts on the builder image. A test asserts that no package in the dependency closure of `pdfkit` declares optional dependencies or an operating system or CPU restriction, and the post-build tests read the file back with an extractor that does not use `pdfkit`.
  - RU: PDF пишет `pdfkit`, закреплённый на точной версии в `devDependencies`. Текст набирается только подмножествами TTF-файлов Onest, которые сборка уже встраивает, вместе с картой ToUnicode, а стандартный шрифт по умолчанию не загружается. Самописный генератор PDF отклонён: извлечение текста в чужих системах не должно зависеть от кода этого репозитория. Браузер без интерфейса отклонён, потому что ему нужны исполняемый файл браузера и системные шрифты в образе сборки. Тест проверяет, что ни один пакет в замыкании зависимостей `pdfkit` не объявляет необязательных зависимостей и ограничений по операционной системе или процессору. Тесты после сборки читают файл обратно извлекателем, который не использует `pdfkit`.
- **Consequences / Последствия**
  - EN: The build gains one dev dependency tree of plain JavaScript and one generated file under 200 KiB. Nothing new is shipped to the browser, and the site's pages, content security policy and headers are unchanged. If the content outgrows one A4 page the build fails rather than producing a second page, so a copy change that does not fit has to be decided by a person.
  - RU: Сборка получает одно дерево зависимостей для разработки на чистом JavaScript и один сгенерированный файл меньше 200 КиБ. В браузер не отправляется ничего нового, страницы сайта, политика безопасности содержимого и заголовки не меняются. Если содержимое перестаёт помещаться на одну страницу A4, сборка падает, а не создаёт вторую страницу, поэтому изменение текста, которое не помещается, решает человек.
- **Drivers / Движущие факторы**
  - EN: Reliable text extraction by third-party parsers; a build that runs offline on the pinned image; a lockfile that installs on every platform; one source of truth for the copy.
  - RU: Надёжное извлечение текста сторонними парсерами; сборка, которая работает без сети на закреплённом образе; lock-файл, который устанавливается на любой платформе; один источник правды для текста.
- **Revisit criteria / Критерии пересмотра**
  - EN: Revisit if a `pdfkit` release adds a native or platform-gated dependency, if it stops embedding a ToUnicode map for TrueType subsets, or if the résumé needs a layout that `pdfkit` cannot produce on one page.
  - RU: Пересмотреть, если в новой версии `pdfkit` появится нативная или платформенно-зависимая зависимость, если она перестанет встраивать карту ToUnicode для подмножеств TrueType или если резюме понадобится вёрстка, которую `pdfkit` не может уложить на одну страницу.

### 6. Journal entry (new)

File: `src/content/journal/<UTC date of the implementation run>-q36-a-one-page-pdf-resume.md`.

```yaml
---
service: portfolio
issue: https://github.com/mctlhq/portfolio/issues/281
proposal_slug: issue-281-q36-a-one-page-pdf-r-sum-generated-by-th
status: in_progress
visibility: public
indexing: noindex
title:
  en: "Q36: A one-page PDF résumé, generated by the build"
  ru: "Q36: PDF-резюме на одну страницу, которое создаёт сборка"
seoTitle: "Q36: A one-page PDF résumé — Dmitrii Mashkov"
decided:
  en: "The build now writes a one-page English résumé, /dmitrii-mashkov-resume.pdf, from data in the repository and the home page's own text, so the two cannot drift apart. The file uses only the site's own font, keeps its text selectable, and stays under 200 KiB; if its content ever outgrows one A4 page, the build stops instead of adding a second page. Nothing links to it yet: the link on the home page and the line in llms.txt come in the next cycle. Checked by automated tests that read the text back out of the file. Not checked by hand in a PDF viewer or an applicant tracking system."
  ru: "Сборка теперь пишет резюме на английском на одну страницу, /dmitrii-mashkov-resume.pdf, из данных в репозитории и текста самой главной страницы, поэтому они не могут разойтись. Файл использует только шрифт сайта, его текст можно выделить, а размер меньше 200 КиБ; если содержимое перестанет помещаться на одну страницу A4, сборка остановится, а не добавит вторую страницу. Ссылок на файл пока нет: ссылка на главной странице и строка в llms.txt появятся в следующем цикле. Проверено автоматическими тестами, которые читают текст обратно из файла. Вручную в просмотрщике PDF и в системе отбора кандидатов не проверялось."
issue_opened_at: '2026-12-09T22:11:03Z'
interventions: []
---
```

Before committing, run `npm test` locally: the journal schema and loader
tests (`test/journal*.test.ts`) validate the in-progress shape. If the schema
requires a field this block lacks, add exactly that field and invent no
evidence (`docs/journal.md`).

## Alternatives

1. **A hand-written PDF writer.** It would avoid a dependency and is small for
   one page of text. The owner rejected it on 2026-12-09: applicant tracking
   systems must extract the text through code this repository does not own.
   Dropped.
2. **A headless browser (Playwright or Puppeteer printing an HTML page).** It
   needs a Chromium binary, system fonts and platform-gated packages on
   `node:26-alpine`, which violates AC2 and the AGENTS.md lockfile rule. It
   would also tempt a résumé page on the site, which is out of scope. Dropped.
3. **`pdf-lib` plus `@pdf-lib/fontkit`.** Also pure JavaScript, but it does
   not wrap text. The script would have to reimplement line breaking that
   pdfkit already does with `linebreak`. The owner has settled on pdfkit.
   Dropped.
4. **Extracting text in the test with `pdfjs-dist`.** It is a real
   third-party extractor, but a large new dependency for a test-only reader
   of a PDF whose shape this repository controls. pdfkit's output (Flate
   streams, hex `Tj`/`TJ`, a ToUnicode CMap) is regular enough for about 150
   lines of reader. The ToUnicode map is exactly what an applicant tracking
   system uses too, so the test exercises the same path. Kept as the fallback
   if the hand-rolled reader proves brittle.

## Platform impact

- **Migrations or data:** none. The service config in
  `services/labs/portfolio/values.yaml` is unchanged.
- **Image:** one extra static file (at most 200 KiB) in the nginx stage, served
  by `location /` with the site's headers. `Dockerfile` is unchanged, and the
  builder runs one more Node script (well under a second).
- **Browser:** no new script, no CSP change. `dist/` gains no `.js`.
  `check-dist` (a) still holds.
- **Dependencies:** `pdfkit@0.21.0` and its plain-JS closure (`fontkit`,
  `linebreak`, `png-js`, `fflate`, `@noble/*`, `restructure`, `unicode-*`,
  `dfa`, `brotli`) as dev dependencies only. The lockfile is regenerated with
  `npm install --package-lock-only` per AGENTS.md.
- **Privacy:** employer names enter the repository in `src/data/resume.json`
  and the PDF only. `test/resume-leak.test.ts` and
  `test/resume-source.test.ts` keep them out of HTML, the MCP catalog and
  `llms.txt`.
- **Risks and mitigations:**
  - *Overflow to two pages.* The build fails and writes no file; the
    implementer stops and reports (AC1).
  - *pdfkit falls back to Helvetica.* The `font:` constructor option and a
    test assertion that there is no `/Type1` and no Helvetica.
  - *A future pdfkit adds a native dependency.* The exact pin plus the
    lockfile-closure test.
  - *Test extractor brittleness.* It targets only the constructs pdfkit
    emits, and a parse failure is a test failure, never a skip.
  - *Implementer run size.* There are six implementation tasks. If the budget
    runs short, cut T4 (the extra `check-dist` fixture case) first, then the
    two-column certification layout, never an acceptance criterion.
