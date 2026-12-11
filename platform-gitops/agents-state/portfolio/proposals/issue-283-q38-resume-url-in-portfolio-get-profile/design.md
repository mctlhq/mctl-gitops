# Design: issue-283-q38-resume-url-in-portfolio-get-profile

## Current state

How the profile reaches an MCP client today:

- `scripts/build-mcp-catalog.mjs` `buildCatalog()` builds the one catalog that both the site (`public/mcp-catalog.json`) and the Worker (`worker/generated/catalog.mjs`) serve. Its `profile` object (around line 196) has five blocks: `about`, `capabilities`, `how_i_work`, `contacts` and `contact_note`. All of them come from `src/i18n/ui.ts` with `source_url` values from `homeUrl(HOME_IDS.*)`. `SITE = 'https://dmitriimashkov.com'` is defined at line 45. The output is deterministic (`test/mcp-catalog-bytes.test.ts`).
- `scripts/mcp-tool-schemas.mjs` registers `portfolio_get_profile` with zod (around line 169): input `z.object({ lang }).strict()`, and an output `z.object({...})` with the same five keys. `buildProtocol()` runs the MCP SDK once and records `tools/list` into `worker/generated/protocol.mjs` (`TOOLS_LIST_RESULT`). zod emits every output object with `additionalProperties: false` and a `required` list in declaration order. `test/fixtures/mcp-0.1.68/tools-list.json` shows this for every tool.
- `worker/tools.mjs` `TOOLS.portfolio_get_profile.run` (line 191) builds the result from `catalog.profile`, picking the language. `worker/result.mjs` `ok(payload)` puts `JSON.stringify(payload)` in `content[0].text` and the payload in `structuredContent`. `worker/dispatch.mjs` line 78 serializes the whole result with `JSON.stringify`.
- The résumé: `scripts/render-resume.mjs` is the only reader of `src/data/resume.json`, enforced by `test/resume-source.test.ts` ("only scripts/render-resume.mjs references the resume data file", which scans `src`, `scripts` and `worker` for the string `resume.json`). It writes `dist/dmitrii-mashkov-resume.pdf` via `const OUT = path.join(DIST_DIR, 'dmitrii-mashkov-resume.pdf');`. `resume.json` holds no file name. Q37's `test/resume-link.test.ts` already derives the file name from the generator with `/const OUT = path\.join\(DIST_DIR, '([^']+\.pdf)'\)/` and ties `src/pages/index.astro` and `public/llms.txt` to it. `test/resume-leak.test.ts` checks that no built HTML, `dist/mcp-catalog.json` or `dist/llms.txt` names Libertex, Magnit or ITM.
- Compatibility tests:
  - `test/support/mcp-compat.ts` `compatProblems(previous, current)` walks recorded schemas. It reports removed properties, type changes, lost input enum values, gained output enum values and newly required inputs. It already accepts an added output property at the schema level.
  - `test/mcp-compat.test.ts`, for every `test/fixtures/mcp-*`, checks `compatProblems(fx.list, current)`. It then validates every current tool result against `fx.list`'s `outputSchema` with `new Validator(tool.outputSchema, '2020-12')` from `@cfworker/json-schema`. Because the recorded schemas carry `additionalProperties: false`, any added output property fails here. That contradicts ADR-0007, which says "A release may add ... output properties".
  - `test/mcp-app-compat.test.ts` deletes `_meta` from the current `tools/list`, then asserts `JSON.stringify(list) === read('tools-list.json')` of `mcp-0.1.68`. It also replays `mcp-0.1.68/tools-call.json` against `createHandler({ catalogJson: catalog.text, ... })` built from the frozen 0.1.68 `catalog.json`, which has no `profile.resume_url`.
  - `scripts/record-mcp-fixtures.mjs --current` writes `test/fixtures/mcp-<package.json version>/{tools-list,catalog,tools-call}.json`. Its call matrix already includes `portfolio_get_profile` for `undefined`, `en` and `ru`.
- Tests that pin the profile shape and would break on a new key:
  - `test/mcp-profile.test.ts` line 17 asserts `keys(p)` equals the five block names.
  - `test/home-profile.test.ts` line 27 iterates `Object.values(p)` and reads `block.source_url` from each value. A string value would make it throw.
- ADR-0007 (`src/content/adr/0007-public-mcp-on-a-worker.md`) has the EN compatibility paragraph at line 64 ("Compatibility rule (issue #250). ...") and the RU paragraph at line 82 ("Правило совместимости (issue #250). ...").
- The MCP App view (`src/mcp-app/view.mjs` `TOOL_OF`) renders only overview, list, card and numbers, not the profile, so it is unaffected.
- `package.json` version is `0.1.74`. The Worker bundle limit is 150 KiB (`.github/workflows/build.yml` "Worker bundle is at most 150 KiB", `scripts/check-worker-bundle.mjs`).

Deployed state checked:
- `$MCTL_GITOPS_ROOT`-equivalent path `/workdir/mctl-gitops/platform-gitops/services/labs/portfolio/values.yaml`: tenant `labs`, image `ghcr.io/mctlhq/portfolio` tag `"0.1.74"`, ingress hosts `labs-portfolio.mctl.ai` and `dmitriimashkov.com`. This confirms the current release is 0.1.74, so the fixture directory is `test/fixtures/mcp-0.1.74/`, and confirms the public origin used in `resume_url`.
- The Cloudflare Worker `portfolio-mcp` deployment is not in mctl-gitops (AGENTS.md: it is deployed by this repository's release workflow). Its live version was not observed in this run. That gap does not affect the design, because the fixture is recorded from the tree, not from the live Worker.
- No mctl MCP tool calls were made. The gitops file was enough for the facts this design relies on.

## Proposed solution

Five commits, in order. The first must land before anything else changes (issue AC1).

1. **Record the 0.1.74 fixture.** Run `node scripts/record-mcp-fixtures.mjs --current` (after `npm run vendor && npm run catalog` if `worker/generated/` is needed) on the unchanged tree. Commit the three files under `test/fixtures/mcp-0.1.74/` alone, e.g. `test: record the 0.1.74 MCP fixture`. Run `npm test`: the existing suite passes unchanged against the new fixture, because nothing differs yet.

2. **Relax output validation in the compat test, following the owner's decision.**
   - In `test/support/mcp-compat.ts`, export `withoutAdditionalProperties(schema)`. It returns a deep copy of a JSON Schema with the `additionalProperties` keyword removed from every schema node. It is schema-aware: it recurses into the values of `properties`, into `items` and into each `anyOf` branch, and deletes only the keyword on schema nodes. A property that happens to be *named* `additionalProperties` inside a `properties` map is kept. All other keywords are copied unchanged.
   - In `test/mcp-compat.test.ts`, build the validator from `withoutAdditionalProperties(tool.outputSchema)` instead of `tool.outputSchema`. `compatProblems` is unchanged.
   - Add synthetic cases. They use a recorded schema (for example `portfolio_metrics` or `portfolio_get_profile` from the first non-0.1.63 fixture) and the same `Validator`:
     - (a) a real result plus an added top-level key, and one with an added key inside a nested object or array item, is valid;
     - (b) a result with one required property deleted is invalid;
     - (c) a result with a property's value changed to another type (for example a string field set to a number) is invalid;
     - (d) a sanity check that the raw recorded schema rejects case (a), which proves the relaxation is what makes it pass;
     - (e) a check that `withoutAdditionalProperties` leaves `required`, `type`, `enum` and `items` equal to the original, and does not mutate the fixture object.
     The existing `compatProblems` cases ("rejects a removed output property, at depth", "rejects a changed type", "accepts added ... properties") stay and cover the schema-level direction.
   - Commit, e.g. `test: validate recorded output schemas with additionalProperties ignored`. Do this before adding the field, so the suite is green at every commit.

3. **Add `resume_url`.**
   - `scripts/build-mcp-catalog.mjs`: read `scripts/render-resume.mjs` as text and extract the file name with `/const OUT = path\.join\(DIST_DIR, '([^']+\.pdf)'\)/`, the same pattern `test/resume-link.test.ts` uses. If there is no match, call `fail('scripts/render-resume.mjs', 'output file name not found')`, using the existing `fail` helper in that script. Set `profile.resume_url = `${SITE}/${name}``, added after `contact_note`. Only the file name is taken. `resume.json` is never read or mentioned, which keeps `test/resume-source.test.ts` green, because its scan looks for the literal string `resume.json`.
   - `scripts/mcp-tool-schemas.mjs`: append `resume_url: z.string()` as the last key of the `portfolio_get_profile` output `z.object`. The description, the input schema and every other tool stay untouched.
   - `worker/tools.mjs` `portfolio_get_profile.run`: append `...(p.resume_url === undefined ? {} : { resume_url: p.resume_url })` after `contact_note`. This is a pass-through with no default: against the frozen 0.1.68 catalog the key is absent and the bytes match the recording, and against the current catalog it is always present. It is placed last so the earlier keys keep their order.
   - Tests:
     - `test/mcp-profile.test.ts`: the key list becomes the five blocks plus `resume_url`. Assert `p.resume_url === 'https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf'` for `lang` absent, `en` and `ru`. Assert the `tools/list` output schema has `properties.resume_url` deep-equal to `{ type: 'string' }` and `required` includes it. Assert the catalog's `profile` keys are exactly the six names, so nothing else about the résumé was added.
     - `test/home-profile.test.ts`: iterate the five named blocks rather than `Object.values(p)`, or skip `resume_url`. The test stays meaningful for the page blocks.
     - `test/mcp-app-compat.test.ts`: in the byte-for-byte test, after deleting `_meta`, find `portfolio_get_profile` and assert its output declares `resume_url` as `{ type: 'string' }` and requires it. Then `delete outputSchema.properties.resume_url` and filter `resume_url` out of `outputSchema.required`, and compare with `read('tools-list.json')` byte for byte as before. Update the header comment to say so. The replay tests are unchanged and still pass, because of the pass-through without a default.
     - A test (in `test/mcp-profile.test.ts`) that the URL's file name equals the generator's `OUT` file name. This ties it to Q37's source of truth.
   - `test/mcp-compat.test.ts` now passes against `mcp-0.1.74` even though the current profile has an extra property, because of commit 2.
   - Commit, e.g. `feat: return resume_url from portfolio_get_profile`.

4. **ADR-0007.** Append the EN sentence to the paragraph at line 64 and the RU sentence to the paragraph at line 82, character for character as in requirements.md, with `additionalProperties` and `tools/list` in backticks. `test/adr.test.ts` must still pass. Commit, e.g. `docs: ADR-0007 allows added output properties against recorded schemas`.

5. **Journal.** Add `src/content/journal/2026-12-10-q38-resume-url-in-portfolio-get-profile.md` with `status: in_progress`, `service: portfolio`, the issue URL, `proposal_slug: issue-283-q38-resume-url-in-portfolio-get-profile`, `visibility: public`, `indexing: noindex`, EN/RU `title`, `seoTitle`, EN/RU `decided` text, `issue_opened_at`, and `interventions: []`, with the fields the journal tests require of an `in_progress` entry. `scripts/close-journal.mjs` fills `pr`, `release`, `merged_at` and `released_at` later, as it did for Q37. The public text names no employer and no internal host.

Why this way:
- Ignoring `additionalProperties` only in the test's in-memory copy follows the owner's decision. It keeps the recorded fixtures as faithful recordings, and it keeps every other constraint enforced.
- Reading the file name from the generator reuses Q37's single source of truth. A rename of the PDF then breaks the build instead of shipping a dead URL, and it respects the "only render-resume reads resume.json" rule.
- A conditional pass-through in the Worker is the only way the 0.1.68 catalog replay can keep answering the recorded bytes. A default would add a key the recording does not have.

## Alternatives

1. **Hard-code `https://dmitriimashkov.com/dmitrii-mashkov-resume.pdf` in `build-mcp-catalog.mjs` and add a test tying it to the generator** (the Q37 pattern for `index.astro`). This is simpler and avoids reading another script's source at build time. It was dropped because the issue says the catalog *takes* the file name from the résumé source, not that a test cross-checks a copy. Either satisfies the URL criterion. The reviewer may prefer this; it is recorded under Open questions.
2. **Extract the file name into a shared module (`scripts/resume-file.mjs`) imported by both `render-resume.mjs` and the catalog.** This is the cleanest single source. It was dropped because it changes `scripts/render-resume.mjs` (the PDF generator is out of scope) and breaks the regex in `test/resume-link.test.ts`.
3. **Emit output schemas without `additionalProperties: false`, or patch the fixture files.** The issue rules out both: future schemas stay strict, and recorded fixtures are evidence, not inputs to edit.
4. **Read the file name from `src/data/resume.json`.** The file has no such field, and adding one would change the résumé data. Referencing it at all breaks `test/resume-source.test.ts`.

## Platform impact

- No migration and no platform configuration change. The site image and the Worker ship through the existing release-please, `release-deploy` and Worker release workflow paths.
- Backward compatibility: additive only. `tools/list` changes in exactly one place: `portfolio_get_profile.outputSchema` gains `properties.resume_url` and a `required` entry. A client that cached an older `tools/list` and validates strictly with `additionalProperties: false` will reject the new result until it lists the tools again. That is the trade-off the ADR-0007 sentence records, and the owner accepted it.
- Resources: the catalog grows by about 70 bytes and the Worker code by a few dozen bytes, far under the 150 KiB bundle limit and the 64 KiB per-result limit (`test/mcp-size.test.ts`).
- Risks and mitigations:
  - A rename of `OUT` in `render-resume.mjs` silently changes the URL. Mitigation: the URL is derived from `OUT`. The build fails if the pattern stops matching, and the literal-URL assertion in `test/mcp-profile.test.ts` makes any change visible.
  - The relaxed validation could hide a real break. Mitigation: synthetic negative cases (missing required, retyped) prove it still fails, and `compatProblems` is unchanged.
  - Employer leak via the catalog. Mitigation: only a file name is taken. `test/resume-leak.test.ts` scans `dist/mcp-catalog.json`, and `test/resume-source.test.ts` stays green.
  - Commit order: if the field lands before the fixture is recorded, the fixture would include the new field and AC1 would be violated. Mitigation: task 1 is a standalone first commit.

## Open questions

- Where the file name comes from: derived from `OUT` in `scripts/render-resume.mjs` (chosen), or a literal tied to it by a test (Alternative 1). See requirements.md.
- The live version of the `portfolio-mcp` Worker was not observed in this run. This does not affect the design, since fixtures are recorded from the tree.
