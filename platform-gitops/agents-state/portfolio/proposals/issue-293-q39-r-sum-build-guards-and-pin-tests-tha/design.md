# Design: issue-293-q39-r-sum-build-guards-and-pin-tests-tha

## Current state

### Résumé renderer

`scripts/render-resume.mjs` (146 lines) reads the hard-coded
`src/data/resume.json` and `src/i18n/ui.ts`, draws one A4 page with pdfkit
0.21.0 and writes the hard-coded `dist/dmitrii-mashkov-resume.pdf`. Margins are
`M = { top: 36, bottom: 36, left: 40, right: 40 }`, the text width is
`W = doc.page.width - M.left - M.right` (515.28 pt). Runs drawn with
`lineBreak: false`, which pdfkit neither wraps nor checks:

- header line (lines 81-86): `data.role` at `M.left` (10.5 pt regular), then
  `data.location` at `M.left + 190` on the same `y`;
- contact row (lines 87-100): `ui.contactItems.en[i].text` at
  `M.left + (i % 2) * colW` with `colW = W / 2`, two items per row (9 pt
  regular, link + underline);
- experience rows (lines 108-116): `row.years` at `M.left` (regular),
  `row.employer` at `M.left + 80` (bold), `row.title` at
  `M.left + 80 + widthOfString(employer) + 12` (regular), all 9 pt.

The only guard is the one-page guard (lines 134-142): a `pageAdded` listener
plus `bufferedPageRange().count !== 1` deletes any existing PDF, prints
`render-resume: content does not fit on one A4 page` and exits 1. Nothing
detects a run that ends past `M.left + W` or overlaps the next run. The
renderer takes no arguments, so a test cannot feed it another data file
without overwriting `src/data/resume.json` or `dist/`.

`test/resume-source.test.ts` asserts that only `scripts/render-resume.mjs`
references `resume.json` among `src/`, `scripts/` and `worker/` (`test/` is not
scanned). `test/resume-pdf.test.ts` reads the built PDF back with its own
parser; all its tests skip when the PDF is absent. Both
`test/resume-pdf.test.ts` and `test/resume-leak.test.ts` run only from the
`build` script in `package.json`, after `astro build` and the renderer; they are
not in `npm test`. The fonts the renderer needs are committed under
`scripts/fonts/` (`onest-latin-400-normal.ttf`, `onest-latin-700-normal.ttf`).

Rough width estimate for the current data (Onest at 9 pt, about 4.8 pt per
character): the widest experience row, `ITM — the IT company of the Magnit
retail chain` + `Development Team Lead`, ends near x = 470 pt against a right
edge at 555.28 pt; the widest contact item, the Telegram text in the right
column, ends near 490 pt; the role at 10.5 pt ends near 175 pt against the
location at 230 pt. So the current data passes the new guard; the implementer
confirms this by running the build (task 6).

### Leak test

`test/resume-leak.test.ts` holds one test, skipped unless `dist/index.html`
exists, with an inline table `[['Libertex', /Libertex/], ['Magnit', /Magnit/],
['ITM', /\bITM\b/]]`. `Magnit` and `Libertex` match inside longer words;
the matching is unreachable without `dist/`.

### Pin tests

Pins in the workflows today (read-only for this cycle):

- `.github/workflows/journal-closure.yml:46`,
  `.github/workflows/release-please.yml:34` and `:150`,
  `.github/workflows/weekly-refresh.yml:31` and `:40`:
  `uses: actions/create-github-app-token@<sha> # v3.3.0`, all identical.
- `.github/workflows/agent-trailer-check.yml:17`:
  `uses: mctlhq/.github/.github/workflows/agent-trailer.yml@<sha>`.

Literal values in tests:

- `test/journal-workflow.test.ts:33` asserts the App-token line with a literal
  SHA and `v3\.3\.0`;
- `test/weekly-refresh-workflow.test.ts:12` holds `const PIN = '...@<sha> #
  v3.3.0'` and line 32-37 asserts exactly two `uses:` lines equal to it;
- `test/agent-trailer-workflow.test.ts:10` holds `const USES = '...@<sha>'` and
  lines 33-38 assert exactly one `uses:` line equal to it and matching
  `/@[0-9a-f]{40}$/`.

`release-please.yml` is not checked by any test today. All three test files run
in `npm test`. Shared test helpers live in `test/support/*.ts` and are imported
as `./support/<name>.ts`.

### Journal

Entries live in `src/content/journal/YYYY-MM-DD-<slug>.md`; the latest is
`2026-12-10-q38-resume-url-in-portfolio-get-profile.md` (`status: complete`).
No entry is `in_progress`, so this cycle may open one (`docs/journal.md`: at
most one in progress).

Deployed state checked:

- `$MCTL_GITOPS_ROOT/services/labs/portfolio/values.yaml`: the service is
  `portfolio` in tenant `labs`, `image.tag: "0.1.75"`, matching
  `package.json` version 0.1.75. This cycle changes only build-time scripts,
  tests and one journal entry, so no deployed configuration is affected.
- GitHub `gh issue view 293 --json createdAt`: `2026-12-10T20:04:50Z`, used for
  `issue_opened_at`.
- mctl MCP tools were not called; the gitops checkout was sufficient for a
  change that touches no runtime behaviour.

## Proposed solution

### 1. Right-margin and overlap guard in `scripts/render-resume.mjs`

**Arguments.** Parse `--data <file>` and `--out <file>` with
`node:util` `parseArgs` (built in, no dependency). Defaults are the current
paths (`path.join(ROOT, 'src/data/resume.json')` and
`path.join(ROOT, 'dist/dmitrii-mashkov-resume.pdf')`); relative arguments
resolve against `process.cwd()`. `OUT` becomes the resolved `--out`, and the
`mkdir` uses `path.dirname(OUT)` instead of `DIST_DIR`. The string
`resume.json` stays in this file only, so `test/resume-source.test.ts` keeps
passing.

**Guard.** Add one helper, called after the font and size of a run are set and
before it is drawn:

```js
const RIGHT = M.left + W;
const problems = [];
function fits(text, x, limit, next) {
  const end = x + doc.widthOfString(text);
  if (end > limit) {
    problems.push(
      next === undefined
        ? `render-resume: "${text}" ends at ${end.toFixed(1)} pt, past the right margin at ${limit.toFixed(1)} pt`
        : `render-resume: "${text}" ends at ${end.toFixed(1)} pt and overlaps "${next}" at ${limit.toFixed(1)} pt`,
    );
  }
}
```

The limit of each run is the `x` of the next run on the same line, else
`RIGHT`; a run whose next run starts past `RIGHT` is also checked against
`RIGHT` (take the smaller limit and report the matching message):

| Run | Font / size | Limit (next) |
| --- | --- | --- |
| `data.role` | regular 10.5 | `M.left + 190` (`data.location`) |
| `data.location` | regular 10.5 | `RIGHT` |
| contact item, `i % 2 === 0`, with an item `i + 1` | regular 9 | `M.left + colW` (item `i + 1`) |
| contact item, last in its row | regular 9 | `RIGHT` |
| `row.years` | regular 9 | `M.left + 80` (`row.employer`) |
| `row.employer` | bold 9 | `RIGHT` (the title starts at `end + 12` by construction, so it can never overlap) |
| `row.title` | regular 9 | `RIGHT` |

The positions, fonts, sizes and draw order stay exactly as they are; the guard
only measures. `widthOfString` is measured with the same font and size the run
is drawn in (for the contact row that is regular 9 pt; underline and link do
not change the advance width).

**Failure.** After `doc.end()` and the existing one-page check is evaluated,
if `problems.length > 0` the script deletes any existing file at `OUT`
(`unlink(OUT).catch(() => {})`), prints each problem with `console.error`,
and `process.exit(1)` before writing. The one-page guard block, its condition
and its message are left byte for byte as they are; the new block sits beside
it. If both fail, both messages are printed (one-page first, as today), exit 1.
The header comment gains one sentence describing the new guard and the two
arguments.

### 2. Renderer test in `test/resume-pdf.test.ts`

Two new tests that do not use the `skip` flag (they need only the committed
fonts, `src/i18n/ui.ts` and node):

- **over-long value**: read `src/data/resume.json`, set
  `experience[0].title` to `'Development Team Lead '.repeat(12).trim()` (well
  past 555 pt at 9 pt), write it into a `mkdtemp` directory under
  `os.tmpdir()`, run `process.execPath scripts/render-resume.mjs --data
  <tmp>/resume-data.json --out <tmp>/out.pdf` with `spawnSync` (cwd `ROOT`),
  and assert `status !== 0`, stderr contains the over-long title verbatim and
  `past the right margin`, and `<tmp>/out.pdf` does not exist. Pre-create
  `<tmp>/out.pdf` with a placeholder byte first, so the test also proves the
  stale file is deleted.
- **overlap**: same, with `role` set to
  `'Senior Platform Engineer and Principal Infrastructure Architect'` (ends
  past `M.left + 190` but well inside the right edge); assert non-zero exit,
  stderr contains the role verbatim, `overlaps` and the location text.

The temporary directory is removed in a `finally`. The existing four tests and
their `skip` flag are unchanged. The test file never writes into `dist/` or
`src/`. Because `resume-pdf.test.ts` is already in the `build` script, the
tests run in every `npm run build` (and therefore in the Docker build); no
`package.json` change is needed.

### 3. Whole-word leak matching in `test/resume-leak.test.ts`

Lift the term table to module scope and make every term whole-word:

```ts
const TERMS: [string, RegExp][] = [
  ['Libertex', /\bLibertex\b/],
  ['Magnit', /\bMagnit\b/],
  ['ITM', /\bITM\b/],
];
function leaks(text: string): string[] {
  return TERMS.filter(([, re]) => re.test(text)).map(([name]) => name);
}
```

The existing dist test calls `leaks(text)` and keeps its file list, its
`skip` flag and its message (`<file> names <name>`). A new test without `skip`
asserts:

- `leaks('worked at Magnit.')` is `['Magnit']`;
- `leaks('Libertex Group')` is `['Libertex']`;
- `leaks('ITM — the IT company')` is `['ITM']`;
- `leaks('order of Magnitude')`, `leaks('SUBMITMENT')` and `leaks('ITMX')` are
  `[]`.

`\b` treats letters and digits as word characters, so `Magnitude`, `ITMX` and
`SUBMITMENT` are not matched, while punctuation, spaces and string boundaries
delimit a word.

### 4. Shape-not-value pin checks

New helper `test/support/action-pins.ts` (test code, no dependency):

```ts
const APP_TOKEN = /^actions\/create-github-app-token@[0-9a-f]{40} # v\d+\.\d+\.\d+$/;
const TRAILER = /^uses: mctlhq\/\.github\/\.github\/workflows\/agent-trailer\.yml@[0-9a-f]{40}$/;

/** Every App-token reference of every file: full SHA, a vX.Y.Z comment, one pin. Returns it. */
export function checkAppTokenPins(files: Record<string, string>): string;
/** Exactly one `uses:` line, the agent-trailer workflow at a full SHA. Returns it. */
export function checkTrailerPin(workflow: string): string;
```

`checkAppTokenPins` collects, per file, every occurrence of
`actions/create-github-app-token` from that text to the end of its line
(trimmed), throws (`assert.fail` with the file name and the reference) when a
file has none, when a reference does not match `APP_TOKEN`, or when the set of
references across all files has more than one member (message lists each file
and its pin). `checkTrailerPin` collects `/^\s*uses:.*$/gm`, throws unless
there is exactly one and its trimmed text matches `TRAILER`.

Test changes, keeping every other assertion:

- `test/journal-workflow.test.ts`: the App-token test replaces the literal
  `assert.match(...@<sha> # v3\.3\.0/)` with
  `checkAppTokenPins({ 'journal-closure.yml': workflow,
  'release-please.yml': releasePlease, 'weekly-refresh.yml': weekly })`
  (the two other files read with `readFileSync`); `repositories: portfolio`,
  `permission-contents: write` and `permission-pull-requests: write` stay.
- `test/weekly-refresh-workflow.test.ts`: `const PIN` is removed; the
  permissions test keeps `permissions:` count 1, `contents: read`, and the
  count of exactly two `uses: actions/create-github-app-token@` lines, and
  calls `checkAppTokenPins` over the same three files instead of comparing to
  `PIN`. Add the synthetic cases here (the App-token rule's main home), built
  without literal SHAs or versions (`const SHA = 'a'.repeat(40)`,
  `const OTHER = 'b'.repeat(40)`, ``const VERSION = ['v3', '3', '0'].join('.')``),
  each asserting `assert.throws`:
  tag ref (`` `@v3 # ${VERSION}` ``), branch ref (`` `@main # ${VERSION}` ``),
  short SHA (`` `@${SHA.slice(0, 7)} # ${VERSION}` ``), missing version comment
  (`` `@${SHA}` ``), two files with different pins
  (`` `@${SHA} # ${VERSION}` `` vs `` `@${OTHER} # ${VERSION}` ``);
  plus one positive case (two files with the same well-formed pin return it).
- `test/agent-trailer-workflow.test.ts`: `const USES` is removed; the
  "calls the reusable workflow" test calls `checkTrailerPin(workflow)`. Add
  synthetic cases: tag ref (`@v1`), branch ref (`@main`), short SHA, two
  `uses:` lines, each `assert.throws`; one positive case.
- A guard test (in `test/weekly-refresh-workflow.test.ts`) reads the source of
  the three test files and asserts none matches `/[0-9a-f]{40}/` or
  `/v\d+\.\d+\.\d+/`, so a literal pin cannot creep back. (The synthetic
  strings build the version from parts, as above, so this guard stays true;
  `docs/journal.md`'s expected text in `journal-workflow.test.ts` contains no
  version string. The regexes in `test/support/action-pins.ts` are written
  with `\d`, not literal digits, and that file is outside the scan anyway.)

No file under `.github/` is edited; the workflows are only read.

### 5. Journal entry

`src/content/journal/2026-12-10-q39-resume-build-guards-and-pin-tests.md`,
following the fields of the Q38 entry:

```yaml
---
service: portfolio
issue: https://github.com/mctlhq/portfolio/issues/293
proposal_slug: issue-293-q39-r-sum-build-guards-and-pin-tests-tha
status: in_progress
visibility: public
indexing: noindex
title:
  en: "Q39: résumé build guards and pin tests that survive a Dependabot bump"
  ru: "Q39: проверки сборки резюме и тесты пинов, которые переживают обновление Dependabot"
seoTitle: "Q39: résumé build guards and pin tests — Dmitrii Mashkov"
decided:
  en: "The résumé build now fails, naming the text, when a line drawn without wrapping would run past the right margin or into the text after it, instead of printing it clipped. The employer-name leak test matches whole words only, so a word such as Magnitude no longer counts as a leak, and synthetic cases prove both directions without a build. The workflow tests no longer hard-code a pinned action SHA: they check that every pin is a full commit SHA with a version comment and that the workflows share one pin, so a Dependabot pin bump is judged in its own pull request instead of turning the test job red."
  ru: "Сборка резюме теперь падает и называет текст, если строка, которая рисуется без переноса, выходит за правое поле или налезает на следующий текст, вместо того чтобы печатать её обрезанной. Тест на утечку названий работодателей сравнивает только целые слова, поэтому слово вроде Magnitude больше не считается утечкой, а синтетические случаи доказывают оба направления без сборки. Тесты воркфлоу больше не содержат зашитый SHA закреплённого action: они проверяют, что каждый пин — полный SHA коммита с комментарием версии и что у воркфлоу один общий пин, поэтому обновление пина от Dependabot оценивается в его собственном pull request, а не делает job test красной."
issue_opened_at: '2026-12-10T20:04:50Z'
interventions: []
---
```

No `pr`, `merged_at`, `release`, `released_at` or `deployed_at`: the closure
workflow records them. If the journal schema requires a body, use the same
body convention as the Q38 entry. If the schema rejects a field as written
here, follow the schema and the Q38 entry, keeping the copy above verbatim.

## Alternatives

- **Pass the data through an environment variable (`RESUME_DATA`) instead of
  `--data`/`--out`.** Dropped: an output override is needed too (the failure
  path deletes `OUT`, and a test must never touch `dist/`), and two explicit
  arguments are easier to see in the `build` script and in a test than ambient
  environment.
- **Let pdfkit clip or wrap with `width`/`ellipsis`.** Dropped: it changes the
  layout and silently shortens copy, which the renderer header already forbids
  ("copy is never shortened to fit"); the issue asks for a failure.
- **Check the built PDF's glyph positions in `test/resume-pdf.test.ts`.**
  Dropped: it would need a text-matrix and width model in the PDF reader,
  is far larger, and catches the problem after the PDF is written instead of
  refusing to write it.
- **Read the expected pin from `release-please.yml` and compare the other files
  to it.** Equivalent in effect, but singles out a human-reserved file as the
  source of truth; comparing all references for equality states the rule
  ("the same one everywhere") directly.
- **Move `resume-leak.test.ts` into `npm test`.** Dropped: its dist scan would
  then run against a stale `dist/` in local `prebuild`, and it is not needed —
  the synthetic test is unskipped and runs on every build.

## Platform impact

- No migration, no runtime change: the nginx image serves the same files; the
  Worker, site pages, `llms.txt` and the MCP catalog are untouched.
- Build: the renderer adds a few `widthOfString` calls (negligible). Two extra
  renderer runs in `resume-pdf.test.ts` add about a second to `npm run build`.
- Risk: the guard trips on the current data (estimate says it will not).
  Mitigation: task 6 runs `npm run build`; if it trips, that is a real defect
  of the current PDF and the cycle stops for an owner decision rather than
  editing the layout (out of scope).
- Risk: the pin checks become too lax. Mitigation: synthetic negative cases
  for each failure shape, and the self-scan guard against literal pins.
- Risk: Dependabot PRs #220 and #239 still red after this ships until rebased;
  expected and out of scope.
- No new dependency; `package.json` and `package-lock.json` are unchanged.
