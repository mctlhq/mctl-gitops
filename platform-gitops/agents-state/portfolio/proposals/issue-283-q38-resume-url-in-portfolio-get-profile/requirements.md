# Q38: resume_url in portfolio_get_profile

## Context

The site now builds a one-page résumé at `https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf` (Q36, #281). Since Q37 (#282) the home page and `llms.txt` link to it. The public MCP server (`dmitriimashkov.com/mcp`, Cloudflare Worker `portfolio-mcp`, ADR-0007) does not expose it yet. An assistant that wants to point a person to the résumé has to scrape the page. This cycle adds one top-level field, `resume_url`, to the result of `portfolio_get_profile`. It is the third of three cycles that replace #273.

Adding an output property is allowed by ADR-0007, but the compatibility test as written forbids it. Every recorded output schema carries `additionalProperties: false`, so `test/mcp-compat.test.ts` would reject the new field against any fixture recorded from a release that did not have it. The owner decided on 2026-12-09 how to resolve this. When current results are validated against a recorded output schema, `additionalProperties` is ignored and every other constraint is kept. `test/mcp-app-compat.test.ts` removes `resume_url` from the `portfolio_get_profile` output schema before its byte-for-byte comparison with the 0.1.68 fixture. This proposal applies those decisions as given.

## User stories

- AS an AI assistant connected to the portfolio MCP server I WANT `portfolio_get_profile` to return the résumé's absolute URL SO THAT I can point a person to the file without scraping the home page.
- AS the site owner I WANT the catalog to carry only the résumé's file name, never its content SO THAT the MCP catalog still names no employer, year or other résumé fact.
- AS a client that recorded an older `tools/list` I WANT the compatibility tests to keep failing on removed, retyped or no-longer-guaranteed output properties SO THAT the rule ADR-0007 states is still enforced after it is loosened for added properties.

## Acceptance criteria (EARS)

Fixture first (issue AC1)
- WHEN this cycle begins, before any change to `tools/list`, THE SYSTEM SHALL have the current release's (0.1.74) MCP surface recorded with `node scripts/record-mcp-fixtures.mjs --current` into `test/fixtures/mcp-0.1.74/` (`tools-list.json`, `catalog.json`, `tools-call.json`), committed on its own with no other change.

The field (issue AC2)
- WHEN `portfolio_get_profile` is called with `lang` absent, `en` or `ru`, THE SYSTEM SHALL return one new top-level field `resume_url` whose value is exactly `https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf`, identical for every `lang`.
- THE SYSTEM SHALL add nothing else about the résumé to the `portfolio_get_profile` result or to the catalog: no employer, year, title, location or any other fact.
- THE SYSTEM SHALL declare `resume_url` in the `portfolio_get_profile` output schema as `{"type":"string"}`, listed in `required`, as the last property, so that the order of every existing property is unchanged.
- WHILE `resume_url` is added, THE SYSTEM SHALL keep the `portfolio_get_profile` description, its input schema, its annotations, and the description, input schema, output schema, annotations and `_meta` of every other tool byte for byte unchanged in `tools/list`.
- THE SYSTEM SHALL build the catalog's `resume_url` from the site origin and the résumé file name that `scripts/render-resume.mjs` writes. It SHALL NOT read `src/data/resume.json`, which keeps `test/resume-source.test.ts` passing unchanged.
- IF the résumé file name cannot be found in `scripts/render-resume.mjs`, THEN `scripts/build-mcp-catalog.mjs` SHALL fail with a message naming that file, and SHALL NOT emit a catalog without `resume_url`.
- WHEN the Worker answers `portfolio_get_profile`, THE SYSTEM SHALL copy `resume_url` from the catalog's `profile.resume_url` with no default or fallback value, and SHALL omit the field when the catalog has no `profile.resume_url`.

Compatibility rule (issue AC3)
- WHEN `test/mcp-compat.test.ts` validates current tool results against a recorded fixture's output schema, THE SYSTEM SHALL validate against a copy of that schema with every `additionalProperties` keyword removed at every depth. Every other constraint (`type`, `required`, `enum`, `items`, nested `properties`, `anyOf`) SHALL be kept.
- THE SYSTEM SHALL pass `test/mcp-compat.test.ts` against every fixture under `test/fixtures/mcp-*`, including the new `mcp-0.1.74`.
- THE SYSTEM SHALL include synthetic cases in `test/mcp-compat.test.ts` showing that, under the relaxed validation:
  - a result with an added top-level or nested output property passes;
  - a result missing a property that the recorded schema requires fails;
  - a result whose property has a different type than recorded fails;
  - `compatProblems` still reports a removed output property and a changed output type.
- WHILE recorded output schemas are relaxed for validation, THE SYSTEM SHALL NOT change the fixture files on disk. The relaxation is applied to an in-memory copy.

MCP App compatibility (issue AC4)
- WHEN `test/mcp-app-compat.test.ts` compares the current `tools/list` (without `_meta`) with `test/fixtures/mcp-0.1.68/tools-list.json`, THE SYSTEM SHALL first assert that `portfolio_get_profile` declares `resume_url` as `{"type":"string"}` and requires it. It SHALL then delete `outputSchema.properties.resume_url`, remove `resume_url` from `outputSchema.required`, and compare the remaining text byte for byte.
- WHEN `test/mcp-app-compat.test.ts` replays the recorded `tools/call` matrix against the frozen 0.1.68 catalog, THE SYSTEM SHALL answer exactly the recorded bytes, both without and with the MCP Apps extension announced.

ADR (issue AC5)
- THE SYSTEM SHALL append the sentence below to the end of ADR-0007's English compatibility paragraph (the paragraph starting "Compatibility rule (issue #250)."), with `additionalProperties` and `tools/list` set as inline code:
  - EN: An output property added since a recorded release is checked as allowed: results are validated against the recorded output schemas with `additionalProperties` ignored and every other constraint kept, so a client that cached an older `tools/list` and rejects unknown properties has to list the tools again.
- THE SYSTEM SHALL append the sentence below to the end of ADR-0007's Russian compatibility paragraph (the paragraph starting "Правило совместимости (issue #250)."), with `additionalProperties` and `tools/list` set as inline code:
  - RU: Выходное свойство, добавленное после записанного релиза, проверяется как допустимое: результаты сверяются с записанными выходными схемами без учёта `additionalProperties`, а все остальные ограничения сохраняются, поэтому клиент, который закешировал более старый `tools/list` и отвергает неизвестные свойства, должен запросить список инструментов заново.

Size and leak (issue AC6)
- THE SYSTEM SHALL keep the Worker bundle within the 150 KiB limit enforced by `scripts/check-worker-bundle.mjs` in `.github/workflows/build.yml`.
- THE SYSTEM SHALL keep `test/resume-leak.test.ts` from Q36 passing. No built HTML page, `dist/mcp-catalog.json` or `llms.txt` names an employer.

Journal
- THE SYSTEM SHALL add this cycle's entry `src/content/journal/2026-12-10-q38-resume-url-in-portfolio-get-profile.md` with `status: in_progress`, `issue: https://github.com/mctlhq/portfolio/issues/283`, `proposal_slug: issue-283-q38-resume-url-in-portfolio-get-profile`, `visibility: public`, `interventions: []`, and the fields the journal tests require. The entry follows the shape of the existing Q36/Q37 entries. `scripts/close-journal.mjs` fills the timestamps that come after merge.

## Out of scope

- Any change to the PDF (`scripts/render-resume.mjs`, `src/data/resume.json`), the home page (`src/pages/index.astro`, `src/i18n/ui.ts`) or `public/llms.txt`.
- Emitting output schemas without `additionalProperties: false` for future releases. `scripts/mcp-tool-schemas.mjs` keeps producing strict schemas.
- Any other Worker change: no new tool, no change to other tools, `worker/dispatch.mjs`, `worker/index.mjs`, `worker/result.mjs`, `worker/guards.mjs` or `worker/wrangler.json`, and no change to `INSTRUCTIONS` or tool descriptions.
- Changing the input-direction or output-direction rules of `compatProblems` in `test/support/mcp-compat.ts` beyond what the synthetic cases need.
- Rewriting or re-recording the existing fixtures `mcp-0.1.63`, `mcp-0.1.67` and `mcp-0.1.68`.

## Open questions

- The issue says "the catalog takes only the file name from the résumé data". The file name is not in `src/data/resume.json`; it exists only as the `OUT` constant of `scripts/render-resume.mjs`. `test/resume-source.test.ts` also forbids any file but `scripts/render-resume.mjs` from mentioning `resume.json`. This proposal reads "the résumé data" as the résumé generator: `scripts/build-mcp-catalog.mjs` reads the `OUT` file name from `scripts/render-resume.mjs` with the same pattern that `test/resume-link.test.ts` (Q37) already uses. It reads nothing else from that file, and it never reads `resume.json`.
- The issue names the fixture version only as "the current version". The repository and the deployed image (`services/labs/portfolio/values.yaml`, `tag: "0.1.74"`) are both at 0.1.74, so the directory is `test/fixtures/mcp-0.1.74/`. If a release lands before the cycle starts, the implementer records whatever `package.json` `version` is at that point, which is what `--current` does anyway.
