# Tasks: issue-293-q39-r-sum-build-guards-and-pin-tests-tha

- [ ] 1. `scripts/render-resume.mjs`: add `--data <file>` / `--out <file>` via
  `node:util` `parseArgs`, defaulting to `src/data/resume.json` and
  `dist/dmitrii-mashkov-resume.pdf`; `mkdir` uses `path.dirname(OUT)`. — DoD:
  running with no arguments reads and writes exactly the same paths as today;
  `test/resume-source.test.ts` still passes (only this file mentions
  `resume.json`).
- [ ] 2. `scripts/render-resume.mjs`: add the `fits(text, x, limit, next)`
  guard from design.md section 1 for the role, location, every contact item
  and the years, employer and title of every experience row, measured in the
  run's own font and size, without moving any run. On any problem: delete any
  file at `OUT`, print each `render-resume: "<text>" ...` message on stderr,
  exit 1, write nothing. The one-page guard block stays byte for byte; update
  the header comment (depends on 1). — DoD: positions, fonts, sizes and draw
  order unchanged; a run ending past `M.left + W` or past the next run's `x`
  fails with its text named.
- [ ] 3. `test/resume-pdf.test.ts`: add the unskipped over-long-title and
  overlap tests (design.md section 2), using a `mkdtemp` directory, `spawnSync`
  of `process.execPath scripts/render-resume.mjs --data ... --out ...`, and a
  pre-created stale `out.pdf` (depends on 2). — DoD: both tests pass, never
  touch `dist/` or `src/`; the existing four tests are unchanged.
- [ ] 4. `test/resume-leak.test.ts`: module-level `TERMS` with `\bLibertex\b`,
  `\bMagnit\b`, `\bITM\b`; a `leaks(text)` function used by the existing dist
  test; a new unskipped synthetic test (design.md section 3). — DoD: the dist
  test keeps its file list, skip flag and message; the synthetic test passes
  without `dist/`.
- [ ] 5. Add `test/support/action-pins.ts` with `checkAppTokenPins` and
  `checkTrailerPin`; rewrite the pin assertions in
  `test/journal-workflow.test.ts`, `test/weekly-refresh-workflow.test.ts` and
  `test/agent-trailer-workflow.test.ts`; add the synthetic cases and the
  no-literal-pin self-scan (design.md section 4). — DoD: no 40-hex string and
  no `v<d>.<d>.<d>` string in the three test files; every other assertion
  (triggers, token scopes, permissions, two App-token steps in
  `weekly-refresh.yml`, step checks, concurrency, docs checks) is kept;
  `journal-closure.yml`, `weekly-refresh.yml` and `release-please.yml` are all
  covered.
- [ ] 6. Add `src/content/journal/2026-12-10-q39-resume-build-guards-and-pin-tests.md`
  with the front matter and EN/RU copy from design.md section 5, verbatim. —
  DoD: the journal schema and loader accept it; it is the only `in_progress`
  entry.
- [ ] 7. Verify (depends on 1-6): `git diff --name-only main` lists nothing
  under `.github/`, nothing in `package.json` or `package-lock.json`;
  `npm test` and `npm run build` pass; the build still prints
  `render-resume: wrote dist/dmitrii-mashkov-resume.pdf` and the existing
  `resume-pdf` tests pass on it. — DoD: both commands exit 0. If the new guard
  trips on the current `src/data/resume.json`, stop and report; do not change
  the résumé layout or content.

## Tests

- [ ] T1. Over-long `experience[0].title` in a temporary data file: renderer
  exits non-zero, stderr contains the title verbatim and
  `past the right margin`, the stale output file is deleted.
- [ ] T2. Long `role` that ends past the location's `x`: renderer exits
  non-zero, stderr contains the role verbatim, `overlaps` and the location.
- [ ] T3. Existing `resume-pdf` tests (one page, text sequence, fonts, links)
  pass unchanged on the PDF built from the current data.
- [ ] T4. Leak synthetic: `Magnit`, `Libertex`, `ITM` as words reported;
  `Magnitude`, `SUBMITMENT`, `ITMX` not reported; runs without `dist/`.
- [ ] T5. App-token pin synthetic: tag ref, branch ref, short SHA, missing
  version comment and two different pins each throw; a consistent well-formed
  pin passes.
- [ ] T6. Trailer pin synthetic: tag ref, branch ref, short SHA and two
  `uses:` lines each throw; a well-formed single line passes.
- [ ] T7. Real workflows: `checkAppTokenPins` over `journal-closure.yml`,
  `weekly-refresh.yml`, `release-please.yml` and `checkTrailerPin` over
  `agent-trailer-check.yml` pass on the committed files.
- [ ] T8. Self-scan: the three workflow test files contain no 40-hex string
  and no `v<d>.<d>.<d>` string.

## Rollback

Revert the implementation pull request's merge commit (`git revert -m 1`)
through a normal pull request. The change is test and build-script only: the
served site, the PDF content and the MCP Worker are unaffected, so no
redeploy or `mctl_rollback_service` is needed. If only the renderer guard
misbehaves, revert `scripts/render-resume.mjs` and the two new tests in
`test/resume-pdf.test.ts`; the pin and leak test changes are independent.
