# Q39: résumé build guards and pin tests that survive a Dependabot bump

## Context

Issue mctlhq/portfolio#293 asks for three small guards, with no visible change
to the site, the résumé PDF or the MCP endpoint:

1. `scripts/render-resume.mjs` draws several runs with `lineBreak: false` (the
   role and location line, the contact row, the experience rows). pdfkit does
   not wrap or clip-check those runs, so an over-long value is printed past the
   right margin or on top of the next run today and the build stays green. The
   renderer must fail instead.
2. `test/resume-leak.test.ts` matches `Magnit` with `/Magnit/`, so it would
   report `Magnitude`. It must match whole words only, like `ITM` already does,
   and the matching must be provable without a `dist/` directory.
3. `test/journal-workflow.test.ts`, `test/weekly-refresh-workflow.test.ts` and
   `test/agent-trailer-workflow.test.ts` hard-code one pinned SHA. Every
   Dependabot pin bump (mctlhq/portfolio#220, mctlhq/portfolio#239) turns
   `test` red for that reason alone. The tests must guard the rule ("pinned by a
   full commit SHA, the same one everywhere"), not one particular SHA.

Items 1 and 2 are the two P3 findings left from the review of
mctlhq/portfolio#284 (Q36). The issue was opened at `2026-12-10T20:04:50Z`
(GitHub `created_at`, copied verbatim for the journal entry's
`issue_opened_at`).

## User stories

- AS the site owner I WANT the résumé build to fail on a line that runs past
  the margin SO THAT a clipped or overlapping PDF is never published.
- AS the site owner I WANT the employer-name leak test to match whole words
  SO THAT an innocent word such as `Magnitude` never fails the build, while a
  real leak still does.
- AS the maintainer reviewing Dependabot pull requests I WANT the pin tests to
  check the shape and consistency of a pin, not its value, SO THAT a pin bump
  is judged in its own pull request and does not turn `test` red.

## Acceptance criteria (EARS)

### Right-margin guard (issue AC 1)

- WHEN `scripts/render-resume.mjs` is about to draw a run with
  `lineBreak: false` (the role, the location, each contact item, and the
  years, employer and title of each experience row) whose end
  (`x + widthOfString(text)` at the run's font and size) lies past the right
  edge of the text area (`M.left + W`) THE SYSTEM SHALL exit non-zero, print a
  message on stderr that starts with `render-resume:` and contains the
  offending text verbatim, and not write the PDF.
- WHEN such a run would end past the `x` of the run drawn after it on the same
  line (role before location; a left-column contact item before the
  right-column item of the same row; years before employer; employer before
  title) THE SYSTEM SHALL exit non-zero, print a message on stderr that starts
  with `render-resume:` and contains the offending text verbatim, and not write
  the PDF.
- WHEN the renderer fails either guard THE SYSTEM SHALL delete any existing PDF
  at its output path, exactly as the one-page guard already does.
- WHILE `src/data/resume.json` and `src/i18n/ui.ts` are unchanged THE SYSTEM
  SHALL render the same one-page PDF as today: same text runs in the same
  order, same positions, fonts, links, title and author; the existing tests in
  `test/resume-pdf.test.ts` pass unchanged.
- WHEN the renderer is run without arguments THE SYSTEM SHALL read
  `src/data/resume.json` and write `dist/dmitrii-mashkov-resume.pdf`, as
  today. WHEN it is given `--data <file>` and/or `--out <file>` THE SYSTEM
  SHALL read that data file and/or write (or delete on failure) that output
  path instead.
- WHEN a test runs the renderer with a data file identical to
  `src/data/resume.json` except for one over-long value THE SYSTEM SHALL report
  a non-zero exit, a stderr message naming that value, and no PDF at the test's
  output path.
- WHILE the one-page guard (`overflow || count !== 1`, message
  `render-resume: content does not fit on one A4 page`) exists THE SYSTEM SHALL
  keep it and its behaviour exactly as they are.

### Leak test matches whole words (issue AC 2)

- WHEN the leak check scans text THE SYSTEM SHALL match each of `Libertex`,
  `Magnit` and `ITM` only as a whole word (`\b<term>\b`).
- WHEN the synthetic cases run THE SYSTEM SHALL report `Magnit`, `Libertex` and
  `ITM` each when it stands as a word, and SHALL NOT report `Magnitude` nor a
  word that merely contains `ITM` (for example `SUBMITMENT` or `ITMX`).
- WHILE `dist/` is absent THE SYSTEM SHALL still run the synthetic cases (only
  the existing dist scan is skipped).

### Pin tests check shape, not value (issue AC 3)

- WHILE `test/journal-workflow.test.ts`, `test/weekly-refresh-workflow.test.ts`
  and `test/agent-trailer-workflow.test.ts` exist THE SYSTEM SHALL NOT contain
  a literal 40-hex SHA or a literal action version in them.
- WHEN the pin tests read `journal-closure.yml`, `weekly-refresh.yml` and
  `release-please.yml` THE SYSTEM SHALL assert that every
  `actions/create-github-app-token` reference is
  `actions/create-github-app-token@<40 lowercase hex> # v<major>.<minor>.<patch>`
  and that all such references across the three files are one and the same
  string.
- WHEN the trailer test reads `agent-trailer-check.yml` THE SYSTEM SHALL assert
  that the workflow has exactly one `uses:` line and that it is
  `uses: mctlhq/.github/.github/workflows/agent-trailer.yml@<40 lowercase hex>`.
- WHILE the pin assertions change THE SYSTEM SHALL keep every other assertion
  of those three files (triggers, token scopes, step counts, the count of two
  App-token steps in `weekly-refresh.yml`, permissions, concurrency, docs
  checks).
- IF a reference uses a tag or branch instead of a SHA, a short SHA, has no
  version comment, or two workflows carry different pins THEN THE SYSTEM SHALL
  fail the check; synthetic cases prove each of these fails.

### Scope guard (issue AC 4)

- WHILE this cycle is implemented THE SYSTEM SHALL NOT change any file under
  `.github/`, and `npm test` and `npm run build` SHALL pass.
- WHEN the cycle lands THE SYSTEM SHALL carry one journal entry for it under
  `src/content/journal/` with `status: in_progress`.

## Out of scope

- Any change to the résumé's content, layout, fonts or file name.
- Any change to workflow files (anything under `.github/`), the Worker, site
  pages or `llms.txt`.
- New leak terms or leak checks on other files.
- Merging, closing, rebasing or reproducing the Dependabot pull requests
  mctlhq/portfolio#220 and mctlhq/portfolio#239; they are rebased after this
  ships.
- Choosing which SHA is pinned; that is decided in the pull request that
  changes the workflow.
- Any new dependency.

## Open questions

- None blocking. The issue does not supply the journal entry's `title` and
  `decided` copy; this proposal supplies it in design.md (EN and RU) so the
  implementer does not invent prose. The reviewer should check that copy.
