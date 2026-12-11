# Tasks: issue-238-q28-the-mcp-answers-how-the-platform-is

- [ ] 1. Create `src/data/platform.json` with the ten steps (`key`, `gate`,
  `actor`, optional `actor_name`, `record.{en,ru}`), the five component slugs
  and the six connections (`from`, `to`, `text.{en,ru}`). Copy every text
  character for character from the tables in requirements.md. — DoD: the file
  matches the tables exactly. Only `approve` and `review-gate` have
  `gate: true`.
- [ ] 2. Create `scripts/platform-data.mjs` with `validatePlatform(data,
  { cycleNodes, projects })` and the id helpers (`stepId`, `connectionId` and
  the section id constants). Every rule is listed in design.md section 2.
  (depends on 1) — DoD: the real file passes, and each listed violation throws
  a message that names its path.
- [ ] 3. Extend `buildCatalog` in `scripts/build-mcp-catalog.mjs` to read,
  validate and emit `approach` (`intro`, `steps`, `gates`, `stack`) and
  `platform` (`components`, `connections`) with `source_url` and `page_url`.
  Update the header comment's input list. (depends on 2) — DoD:
  `npm run catalog` writes a deterministic catalog. A blank `ru` in
  `platform.json` makes it exit non-zero.
- [ ] 4. Add the three tools to `worker/tools.mjs` (`TOOLS` order:
  `portfolio_get_architecture`, `portfolio_get_devloop`,
  `portfolio_get_principles`). Add their `DESCRIPTIONS` (R15) and the new
  `INSTRUCTIONS` paragraph (R14). Do not touch the existing four. (depends
  on 3) — DoD: there are no new imports in `worker/`, and the results match
  the shapes in R4, R6 and R7.
- [ ] 5. Add the three `registerTool` definitions, with output schemas, to
  `scripts/mcp-tool-schemas.mjs` after `portfolio_metrics`. (depends on 4) —
  DoD: `worker/generated/protocol.mjs` lists seven tools, and the first four
  are byte-identical to `test/fixtures/mcp-0.1.63/tools-list.json`.
- [ ] 6. Add the ten new keys to `src/i18n/ui.ts`, per the requirements copy
  table. — DoD: the existing `ui` EN/RU parity tests pass.
- [ ] 7. Page changes. (depends on 1, 2, 6) — DoD: after `npm run build`,
  `dist/approach/index.html` contains every id the catalog references, there
  are still exactly three `<Details`, and there is no new `<script>`.
  1. Add an optional `id` prop to `src/components/Details.astro`.
  2. Replace the `GATE` literal in `src/components/CycleDiagram.astro` with
     the gates from `platform.json`.
  3. Create `src/components/PlatformBlocks.astro`, following the markup in
     design.md section 6, using the id helpers and `data-field` spans.
  4. Wire everything into `src/pages/approach.astro`:
     `id="approach-intro"`, `<PlatformBlocks />` after the figure,
     `id="gates"` and `id="stack"`.
  5. Add minimal styles to `src/styles/site.css`, using existing tokens only.
- [ ] 8. Replace the MCP paragraph of `public/llms.txt` with the
  requirements text. — DoD: `dist/llms.txt` names seven tools.
- [ ] 9. Update the existing tests, as described in design.md section 8.
  (depends on 5, 8)
  - `test/mcp-fixtures.test.ts`: the fixture becomes a prefix of
    `tools/list`; compare `initialize` without `instructions` and assert
    the R14 text.
  - `test/mcp-parity.test.ts`: exempt `tools/list` and `initialize` from
    byte parity.
  - `test/mcp-size.test.ts`: add the three tools in both languages.
  - `test/llms-txt.test.ts`: the new `EXPECTED`.
  - `test/approach.test.ts`: no `GATE` literal.
- [ ] 10. Add the new tests (T1 to T5 below) and register each file in the
  `test` script of `package.json`. Run the dist-dependent test in the same
  place as the existing post-build checks (see `build.yml`), so `prebuild`
  never needs `dist/`. (depends on 7, 9) — DoD: `npm test` and
  `npm run build` pass locally. The dist test passes after the build.
- [ ] 11. Add the journal entry
  `src/content/journal/<date>-q28-the-mcp-answers-how-the-platform-is-built.md`
  (`status: in_progress`, `visibility: public`, `interventions: []`, same
  shape as the q27 entry). Its `decided` field (EN and RU) names the new
  tools and sections, the one source, the corrected Deploy and
  `mctl-gitops -> cluster` lines, and that ADR-0007 is unchanged. — DoD: the
  journal tests pass, and at most one entry is `in_progress`.
- [ ] 12. Run the full build and confirm the bundle and cold-start checks.
  Regenerate `package-lock.json` only if needed, and then only with
  `npm install --package-lock-only` (no new dependency is expected). — DoD:
  `scripts/check-worker-bundle.mjs` stays under its limit,
  `test/mcp-cold-start.test.ts` passes, and there is no `.js` file in
  `dist/`.

## Tests

- [ ] T1. `test/mcp-platform-data.test.ts`: `validatePlatform` accepts the
  real file. It throws for each of these mutated copies:
  - a blank `ru`, a missing `en` and a whitespace-only text;
  - 9 or 11 steps;
  - an unknown actor;
  - `actor_name` on a non-agent step, or missing on an agent step;
  - an unknown `from`/`to`;
  - a connection or component naming a project set `private: true`;
  - a non-platform component;
  - a duplicate key or pair;
  - an unknown key.
- [ ] T2. `test/mcp-platform-tools.test.ts`: tool behaviour through the
  official SDK client, for each new tool with `en`, `ru` and no `lang`.
  - Every result validates against its `outputSchema`.
  - The devloop step names equal `ui.cycleNodes[lang]`, the gate indices are
    exactly [3, 5], and `actor_name` is present exactly on agent steps.
  - `principles` has 4 gate items and 13 stack items, equal to
    `ui.detailsGatesItems[lang]` and `ui.detailsStackItems[lang]`.
  - In `architecture`, the components are the five platform slugs in
    `portfolio_list_projects` order, `role` is the card summary, and every
    `from` and `to` is in the slugs plus `cluster` and `site`.
  - An invalid `lang` or an extra key gives `isError`.
- [ ] T3. `test/approach-platform.test.ts` (after build): checks against
  `dist/`, for both languages.
  - Every `source_url` fragment exists as an `id` in
    `dist/approach/index.html`, and every `page_url` fragment exists in
    `dist/work/index.html`.
  - The text of each item equals what the page shows: the intro, steps
    (name, actor label, actor_name, record), connections, gates and stack.
  - The diagram's `is-gate` node indices equal the devloop `gate: true`
    indices.
  - `dist/` contains no `.js` file.
- [ ] T4. `test/mcp-fixtures.test.ts`: covers R1 and R14.
  - The 0.1.63 `tools-list.json` text, minus its closing `]}`, followed by
    `,`, is a prefix of `TOOLS_LIST_RESULT`.
  - The tool names are the seven, in order.
  - `initialize` equals the fixture apart from version and `instructions`,
    and `instructions` equals the R14 text.
- [ ] T5. `test/mcp-size.test.ts`: every result of the three new tools in
  `en` and `ru` is at most 65536 bytes. `test/mcp-catalog.test.ts` and
  `test/mcp-catalog-bytes.test.ts` still pass: two generations are
  byte-identical, and the digest equals the SHA-256 of
  `public/mcp-catalog.json`.
- [ ] T6. These run unchanged and pass:
  - `test/mcp-cold-start.test.ts`;
  - `test/check-worker-bundle.test.ts`;
  - `test/approach.test.ts` (three `<Details`);
  - `test/cycle-diagram.test.ts`;
  - `test/llms-txt.test.ts` (new `EXPECTED`);
  - `test/mcp-parity.test.ts` (with the two exemptions).

## Rollback

- **Worker:** follow the documented manual rollback in `docs/mcp-worker.md`
  (`wrangler versions deploy` to the previous version, in the
  `cloudflare-production` environment). It moves only the Worker. The four
  existing tools are unchanged, so clients of 0.1.64 are not affected either
  way.
- **Site:** `mctl_rollback_service(team_name=labs, component_name=portfolio,
  target_tag=0.1.64)` restores the previous `/approach/`. The site and the
  Worker then briefly disagree on the digest until both point at the same
  release. That is the known bounded window of ADR-0007.
- **Code:** revert the merge commit through a normal pull request. The next
  release redeploys both from one tag. No data or state migration needs to
  be undone.
