# Tasks: issue-248-q29-close-the-open-review-findings-on-th

- [ ] 1. In `worker/tools.mjs` `check()`, replace `!allowed[key]` with
  `!Object.hasOwn(allowed, key)` and change "the four tools" to "the seven
  tools" in its doc comment. — DoD: no other line in `worker/` changes; no
  new import in any `worker/` file.
- [ ] 2. Add the cases `extra constructor key`
  (`call('portfolio_metrics', { constructor: 1 })`) and `extra __proto__ key`
  (`call('portfolio_metrics', JSON.parse('{"__proto__":1}'))`) to `cases` in
  `test/mcp-parity.test.ts`, plus an assertion that the second case's
  `JSON.stringify` body contains `"__proto__"`. (depends on 1) — DoD: the
  parity test passes and both handlers refuse both cases.
- [ ] 3. Add a test to `test/mcp-platform-tools.test.ts` that calls each of
  the seven tools with valid arguments plus an own `constructor`,
  `toString` or `__proto__` key (built with `JSON.parse`) and asserts
  `isError: true` with text starting `MCP error -32602: `. (depends on 1) —
  DoD: 21 refusals asserted; the test fails if task 1 is reverted.
- [ ] 4. In `src/pages/approach.astro` import `IDS` from
  `../lib/platform-ids.mjs` and use `IDS.intro`, `IDS.gates`, `IDS.stack`
  for the three ids. — DoD: no `approach-intro`, `gates` or `stack` string
  literal used as an id in the file; built ids unchanged.
- [ ] 5. Add `connectionDirection: { en: 'leads to', ru: 'ведёт к узлу:' },`
  to `src/i18n/ui.ts` and, in `src/components/PlatformBlocks.astro`, add
  `<span class="visually-hidden"><Lang en={ui.connectionDirection.en} ru={ui.connectionDirection.ru} /> </span>`
  right after the `aria-hidden` arrow in the `n === 1` branch. — DoD: the
  arrow stays `aria-hidden="true"`; each connection `<li>` contains one
  `visually-hidden` span with `.l.en` and `.l.ru` children; `test/ui.test.ts`
  (both-languages check) passes.
- [ ] 6. Add a test to `test/mcp-platform-tools.test.ts` that maps
  `architecture.components.length` from `src/data/platform.json` to an
  English number word (array `zero`..`twelve`) and asserts the
  `portfolio_get_architecture` description in tools/list contains
  `the <word> platform projects`. — DoD: passes today with `five`; fails if
  a component is added or removed without updating the description;
  `test/mcp-fixtures.test.ts` and `test/mcp-tools.test.ts` unchanged and
  green.
- [ ] 7. Replace the first highlight of `src/content/projects/mctl-gitops.en.md`
  with `- self-healing sync: Argo CD returns any drift to the state in Git`
  and of `src/content/projects/mctl-gitops.ru.md` with
  `- самовосстанавливающаяся синхронизация: Argo CD возвращает любое отклонение к состоянию в Git`.
  — DoD: other highlights and front matter unchanged; neither file contains
  `60`.
- [ ] 8. Run `npm test`. (depends on 1-7) — DoD: all tests pass, including
  `test/check-worker-bundle.test.ts` and `test/mcp-cold-start.test.ts`;
  `package.json` and `package-lock.json` unchanged.

## Tests

- [ ] T1. `test/mcp-parity.test.ts`: `extra constructor key` and
  `extra __proto__ key` on `portfolio_metrics` match the 0.1.63 baseline
  (refused, `-32602` prefix).
- [ ] T2. `test/mcp-platform-tools.test.ts`: all seven tools refuse an extra
  own `constructor`, `toString` and `__proto__` key.
- [ ] T3. `test/mcp-platform-tools.test.ts`: the count word in the
  architecture description equals `architecture.components.length`.
- [ ] T4. `test/mcp-fixtures.test.ts`: the four 0.1.63 tools/list entries
  are still byte-identical (unchanged test).
- [ ] T5. `test/approach-platform.test.ts` (runs against a built site): ids
  `approach-intro`, `gates`, `stack` and the connection fields still
  resolve. Reviewer step, not an acceptance criterion: listen to one
  connection with a screen reader in EN and RU.
- [ ] T6. `test/check-worker-bundle.test.ts`, `test/mcp-cold-start.test.ts`
  pass unchanged.

## Rollback

Every change is source-only and ships in one release. Revert the merge
commit on a branch, open a PR, and let release-please cut a patch release;
the release workflow redeploys the site via mctl and the `portfolio-mcp`
Worker via its protected workflow. If only the Worker needs to go back, the
same release workflow's rollback path restores the previous Worker version.
No data or gitops state to undo.
