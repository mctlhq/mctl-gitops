# Tasks: issue-283-q38-resume-url-in-portfolio-get-profile

- [ ] 1. Record the current release's MCP surface. On the unchanged tree, run `npm run vendor && npm run catalog` if needed, then `node scripts/record-mcp-fixtures.mjs --current`. — DoD: `test/fixtures/mcp-0.1.74/{tools-list,catalog,tools-call}.json` exist (the version is whatever `package.json` says, currently 0.1.74). They are committed in their own commit containing no other file, and `npm test` passes.
- [ ] 2. Relax recorded output schemas for result validation (depends on 1). Add the schema-aware `withoutAdditionalProperties(schema)` to `test/support/mcp-compat.ts`. It deep-copies the schema and removes the `additionalProperties` keyword from schema nodes (via `properties` values, `items` and `anyOf`), and keeps every other keyword. Use it for the `Validator` in `test/mcp-compat.test.ts`. — DoD: the fixture files are untouched, `compatProblems` is unchanged, and `npm test` passes.
- [ ] 3. Synthetic cases in `test/mcp-compat.test.ts` (depends on 2). — DoD: these tests exist and pass:
  - an added top-level and a nested output property validate under the relaxed schema;
  - the raw recorded schema rejects the same result;
  - a result missing a required property fails;
  - a retyped property value fails;
  - `withoutAdditionalProperties` preserves `required`, `type`, `enum` and `items` and does not mutate its input.
- [ ] 4. Catalog field (depends on 1). In `scripts/build-mcp-catalog.mjs`, read the `OUT` file name from `scripts/render-resume.mjs` with `/const OUT = path\.join\(DIST_DIR, '([^']+\.pdf)'\)/`, `fail(...)` if it does not match, and set `profile.resume_url = `${SITE}/${name}`` after `contact_note`. — DoD: `public/mcp-catalog.json` has `profile.resume_url` = `https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf` and no other new résumé data. `resume.json` is not mentioned. `test/resume-source.test.ts` and `test/mcp-catalog-bytes.test.ts` pass.
- [ ] 5. Output schema (depends on 4). Append `resume_url: z.string()` as the last key of the `portfolio_get_profile` output object in `scripts/mcp-tool-schemas.mjs`. — DoD: in `tools/list`, `portfolio_get_profile.outputSchema.properties.resume_url` is `{"type":"string"}` and is last in `required`. The description, the input schema and every other tool are byte-identical to `test/fixtures/mcp-0.1.74/tools-list.json`.
- [ ] 6. Worker pass-through (depends on 4). In `worker/tools.mjs` `portfolio_get_profile.run`, append `...(p.resume_url === undefined ? {} : { resume_url: p.resume_url })` after `contact_note`, with no default. — DoD: no other line in `worker/` changes, and the current catalog yields `resume_url` for every `lang`.
- [ ] 7. Update the profile tests (depends on 5, 6). — DoD:
  - `test/mcp-profile.test.ts` expects the six keys and the exact URL for `lang` absent, `en` and `ru`, and the schema entry `{ type: 'string' }` in `required`.
  - It also checks that the catalog `profile` has exactly the six keys and that the URL's file name equals the generator's `OUT`.
  - `test/home-profile.test.ts` iterates only the five page blocks.
  - All pass.
- [ ] 8. Update `test/mcp-app-compat.test.ts` (depends on 5, 6). After `_meta` removal: assert that `portfolio_get_profile` declares and requires `resume_url`, delete it from `outputSchema.properties` and `outputSchema.required`, then compare with `mcp-0.1.68/tools-list.json` byte for byte. Update the header comment. — DoD: the byte comparison and both replay tests pass unchanged against the 0.1.68 catalog.
- [ ] 9. ADR-0007 (independent). Append the EN sentence to the paragraph starting "Compatibility rule (issue #250)." and the RU sentence to the paragraph starting "Правило совместимости (issue #250).", character for character, with `additionalProperties` and `tools/list` in backticks:
  - EN: An output property added since a recorded release is checked as allowed: results are validated against the recorded output schemas with `additionalProperties` ignored and every other constraint kept, so a client that cached an older `tools/list` and rejects unknown properties has to list the tools again.
  - RU: Выходное свойство, добавленное после записанного релиза, проверяется как допустимое: результаты сверяются с записанными выходными схемами без учёта `additionalProperties`, а все остальные ограничения сохраняются, поэтому клиент, который закешировал более старый `tools/list` и отвергает неизвестные свойства, должен запросить список инструментов заново.
  — DoD: both sentences are present exactly as above and `test/adr.test.ts` passes.
- [ ] 10. Journal entry. Add `src/content/journal/2026-12-10-q38-resume-url-in-portfolio-get-profile.md` with `status: in_progress`, `service: portfolio`, `issue: https://github.com/mctlhq/portfolio/issues/283`, `proposal_slug: issue-283-q38-resume-url-in-portfolio-get-profile`, `visibility: public`, `indexing: noindex`, EN/RU `title`, `seoTitle`, EN/RU `decided`, `issue_opened_at` and `interventions: []`, shaped like the Q36/Q37 entries. — DoD: the journal tests pass, and the text names no employer and no internal hostname.
- [ ] 11. Full verification (depends on all). — DoD: `npm test` passes, `npm run build` passes (including `test/resume-leak.test.ts`, `test/resume-link.test.ts`, `test/home-profile.test.ts` and `scripts/check-dist.mjs`), and the Worker bundle check reports at most 153600 bytes.

## Tests

- [ ] T1. `test/mcp-compat.test.ts`: the current `tools/list` and every tool result are compatible with each of `mcp-0.1.63`, `mcp-0.1.67`, `mcp-0.1.68` and `mcp-0.1.74`, with results validated with `additionalProperties` ignored.
- [ ] T2. `test/mcp-compat.test.ts` synthetic cases:
  - added property, top-level and nested: passes;
  - the raw strict schema rejects it;
  - missing required property: fails;
  - retyped value: fails;
  - the existing `compatProblems` cases (removed property at depth, changed type, removed tool, input rules) still pass.
- [ ] T3. `test/mcp-profile.test.ts`:
  - `resume_url === 'https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf'` for `lang` absent, `en` and `ru`;
  - the output schema declares it as a string and requires it;
  - the description and input schema are unchanged;
  - the catalog `profile` keys are exactly `about`, `capabilities`, `how_i_work`, `contacts`, `contact_note` and `resume_url`;
  - the file name equals the `OUT` of `scripts/render-resume.mjs`.
- [ ] T4. `test/mcp-app-compat.test.ts`: `tools/list` minus `_meta` and minus `resume_url` equals the 0.1.68 fixture byte for byte. The replay of `tools-call.json` against the 0.1.68 catalog answers the recorded bytes, with and without the MCP Apps extension.
- [ ] T5. `test/home-profile.test.ts` (after build): every page block still resolves and equals the page text.
- [ ] T6. `test/resume-source.test.ts`, `test/resume-leak.test.ts` (after build), `test/mcp-size.test.ts`, `test/mcp-catalog-bytes.test.ts`, `test/mcp-fixtures.test.ts`, `test/mcp-tools.test.ts` and `test/check-worker-bundle.test.ts` pass unchanged.
- [ ] T7. `test/adr.test.ts` and the journal tests pass with the ADR sentences and the new entry.

## Rollback

All changes are additive and ship through the normal release path.

- To roll back the site: `mctl_rollback_service` for `labs/portfolio` to tag `0.1.74`.
- To roll back the Worker: re-run the repository's release-triggered Worker workflow for the previous release in the `cloudflare-production` environment (the only allowed path per AGENTS.md).
- In code: revert the `feat:` commit (tasks 4 to 8). The 0.1.74 fixture, the relaxed validation and the ADR sentence can stay, because they are correct without the field. Reverting the field does not violate compatibility against `mcp-0.1.74`, which does not contain `resume_url`.
- A later release that has recorded a fixture containing `resume_url` can no longer remove it, by ADR-0007. In that case, fix forward instead of reverting.
