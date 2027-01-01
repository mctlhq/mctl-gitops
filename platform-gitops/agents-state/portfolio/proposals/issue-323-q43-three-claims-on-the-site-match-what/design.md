# Design: issue-323-q43-three-claims-on-the-site-match-what

## Current state
- `src/i18n/ui.ts` line ~102: `statServices: { en: 'Services in production', ru: 'Сервисов в проде' }`, used by `src/pages/approach.astro` (`<Stat ... labelEn={ui.statServices.en} ...>`) and checked by key in `test/mcp-app-host.test.ts` (key list only, not text).
- `capabilityItems` (ui.ts ~148 EN, ~163 RU): the "Agentic delivery systems" body contains "with explicit human gates before implementation and before merge."
- `detailsGatesItems` (ui.ts ~322): third item in each language is "Every pull request passes an automated reviewer; ...". Length of four is pinned by `test/approach.test.ts`; content is compared against MCP output in `test/mcp-platform-tools.test.ts` via `ui.detailsGatesItems[l]` (follows ui.ts, no literal).
- `test/ui.test.ts` ~lines 215-240 pins the full capability bodies verbatim, including the old sentence.
- Latest journal entry: `src/content/journal/2026-12-10-q40-drift-cleanup.md` gives the front matter shape.
- The recorded fixtures under `test/fixtures/mcp-*` contain old strings; they are history and not under `src/`.

Deployed state checked: none needed; this is a static-copy change, no deployed configuration is asserted.

## Proposed solution
1. Edit the six strings in `src/i18n/ui.ts` exactly as in requirements.md. For the capability body, change only the first sentence's tail ("— with human approval before implementation and an automated review gate before merge."); keep ". Remote MCP servers in production: ..." and the RU equivalent untouched.
2. Update the pinned EN and RU capability bodies in `test/ui.test.ts` to the new text.
3. Add a test in `test/ui.test.ts` that reads `src/i18n/ui.ts` as text and asserts none of the six forbidden strings is present (it also should be run over `src/` recursively, using `node:fs` readdir, since criterion 2 is about `src/`). Also assert `statServices` and the third `detailsGatesItems` item equal the new copy, and that items 1, 2, 4 are unchanged.
4. Add a journal entry `src/content/journal/2026-<date>-q43-three-claims-match-platform.md` following the q40 front matter: `issue: https://github.com/mctlhq/portfolio/issues/323`, `proposal_slug: issue-323-q43-three-claims-on-the-site-match-what`, `status: in_progress`, `visibility: public`, EN and RU `title` and `decided`, `issue_opened_at` set to the issue's creation time (from the issue, not invented), `interventions: []`, and no merge/release/deploy timestamps or `pr`/`release`, following how other in-progress entries omit them.

## Alternatives
- Exclude previews from the count in `scripts/snapshot-metrics.mjs`: changes numbers, explicitly out of scope.
- Only a grep-based test over all of `src/`: chosen as a complement, but exact-value assertions catch wrong replacements too.
- Rewrite the About/hero text: out of scope.

## Platform impact
No migration, no new dependency, no metrics change, CSP and scripts untouched. Risk: character-level drift in copy (em dash, ё); mitigated by exact-equality tests. Risk: the new forbidden-string test matching itself if placed under `src/`; it lives in `test/`.
