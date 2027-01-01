# Tasks: issue-323-q43-three-claims-on-the-site-match-what

- [ ] 1. Edit `statServices`, the capability body first sentence (EN and RU) and `detailsGatesItems` item 3 (EN and RU) in `src/i18n/ui.ts` — DoD: six strings match the issue character for character; everything else in the file unchanged.
- [ ] 2. Update the pinned capability bodies in `test/ui.test.ts` (depends on 1) — DoD: test passes with new text, other entries unchanged.
- [ ] 3. Add tests for the six forbidden strings over `src/` and exact-value checks for the new strings (depends on 1) — DoD: reverting any one string makes the test fail.
- [ ] 4. Add the journal entry for issue #323 (depends on 1) — DoD: schema validates at build; real issue link; no made-up merge/release times.
- [ ] 5. Confirm `src/data/metrics.json` is untouched — DoD: no diff on that file.

## Tests
- [ ] T1. `npm test` passes, including the new forbidden-string and exact-copy tests.
- [ ] T2. Build passes (`npm run build`, including `scripts/check-dist.mjs`).

## Rollback
Revert the merge commit; copy returns to previous wording, nothing else depends on it.
