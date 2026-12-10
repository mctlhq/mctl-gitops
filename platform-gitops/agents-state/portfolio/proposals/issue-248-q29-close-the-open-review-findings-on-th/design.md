# Design: issue-248-q29-close-the-open-review-findings-on-th

## Current state

- `worker/tools.mjs` `check(args, allowed)` loops over `Object.keys(args)` and
  refuses a key only when `!allowed[key]`. `allowed` is a plain object
  literal such as `{ lang: true }` or `{}`, so `allowed.constructor` is
  `Object` and `allowed.toString` is a function, both truthy. An own
  `__proto__` key (which `JSON.parse` creates as an ordinary own property in
  the request body) looks up `allowed.__proto__`, that is
  `Object.prototype`, also truthy. All three are accepted today. `TOOLS`
  calls `check()` for all seven tools. `worker/dispatch.mjs` already has
  `has = (o, k) => Object.prototype.hasOwnProperty.call(o, k)` for the tool
  name lookup, which is why the tool name path is safe and the argument path
  is not.
- The frozen 0.1.63 handler (`test/support/mcp-baseline-0.1.63/tools.mjs`)
  validates with `z.object({...}).strict()` (zod 4.6.7).
  `test/mcp-parity.test.ts` compares the two handlers per case; for a
  `-32602` tool error it compares `isError` and the `MCP error -32602: `
  prefix. Cases are built with `call(name, args)` and serialised by
  `post()` in `test/support/mcp.ts` with `JSON.stringify`. An object literal
  `{ __proto__: 1 }` sets the prototype and creates no own key, so the
  `__proto__` case has to be built with `JSON.parse('{"__proto__":1}')`.
- `src/pages/approach.astro` line 21 writes `id="approach-intro"`, line 33
  `<Details id="gates" ...>` and line 53 `<Details id="stack" ...>`.
  `src/lib/platform-ids.mjs` exports `IDS = { intro: 'approach-intro',
  gates: 'gates', stack: 'stack', devloop: 'devloop-steps', architecture:
  'architecture' }`, which `src/components/PlatformBlocks.astro` and
  `scripts/build-mcp-catalog.mjs` already use.
- `src/components/PlatformBlocks.astro` renders each connection as
  `from`, then `<span aria-hidden="true"> → </span>`, then `to`. The arrow is
  the only carrier of direction and is hidden from assistive technology. The
  repository already uses `span.visually-hidden` with a `<Lang>` pair for
  screen-reader-only copy (`Details.astro`, `Breadcrumb.astro`,
  `Nav.astro`); the class is defined in `src/styles/` (clip-path pattern).
  `<Lang>` renders `<span class="l en">` / `<span class="l ru" lang="ru">`.
- `DESCRIPTIONS.portfolio_get_architecture` in `worker/tools.mjs` contains
  "the five platform projects". `src/data/platform.json`
  `architecture.components` has five entries today. The description is also
  pinned in `test/mcp-tools.test.ts` and flows into tools/list through
  `scripts/mcp-tool-schemas.mjs`. `test/mcp-fixtures.test.ts` pins the four
  0.1.63 entries byte for byte against `test/fixtures/mcp-0.1.63/tools-list.json`.
- `src/content/projects/mctl-gitops.en.md` / `.ru.md` line 12: "self-healing
  sync every 60 seconds" / "самовосстанавливающаяся синхронизация каждые 60
  секунд".
- Bundle and cold-start budgets: `scripts/check-worker-bundle.mjs`,
  `test/check-worker-bundle.test.ts`, `test/mcp-cold-start.test.ts`, all in
  `npm test`. `worker/wrangler.json` `compatibility_date` is `2026-12-07`;
  `Object.hasOwn` (ES2022) is available in Workers and in Node 24.

Deployed state checked:

- `$MCTL_GITOPS_ROOT/argocd/values.yaml` line 46:
  `timeout.reconciliation: 180s` under `configs.cm`. Confirms finding 5:
  the card's "every 60 seconds" is wrong.
- `$MCTL_GITOPS_ROOT/bootstrap/templates/bootstrap/applicationset-apps.yaml`
  and `root-app.yaml`: `selfHeal: true`. The "self-healing" claim stays
  true.
- `$MCTL_GITOPS_ROOT/services/labs/portfolio/` exists: the site is the
  `portfolio` service of tenant `labs`. Nothing in this proposal changes its
  deployed configuration, so no mctl MCP tool call was made.
- Not checked: the deployed Worker `portfolio-mcp` (deployed by this
  repository's release workflow, not visible through mctl). Not needed: the
  change ships through the normal release.

## Proposed solution

1. `worker/tools.mjs`: in `check()`, replace `if (!allowed[key])` with
   `if (!Object.hasOwn(allowed, key))`. The later reads `allowed.lang`,
   `allowed.group`, `allowed.slug` stay as they are: those keys are never
   prototype names. Update the doc comment from "the four tools" to "the
   seven tools". No other worker change, no new import.
2. `test/mcp-parity.test.ts`: add two entries to `cases`:
   `{ name: 'extra constructor key', body: call('portfolio_metrics', { constructor: 1 }) }`
   and
   `{ name: 'extra __proto__ key', body: call('portfolio_metrics', JSON.parse('{"__proto__":1}')) }`.
   `JSON.stringify` writes the own `__proto__` key, so the request body
   carries it. The existing loop compares them with the baseline. Add a small
   assertion that the serialised body of the second case contains
   `"__proto__"`, so the case cannot silently degrade to `{}`.
3. `test/mcp-platform-tools.test.ts`: a new test that, for each of the seven
   tool names and each of `constructor`, `toString`, `__proto__`, sends
   valid arguments (`{ slug: 'mctl-api' }` for `portfolio_get_project`, `{}`
   otherwise) plus the extra own key (built through `JSON.parse`) via the raw
   handler (`callTool` / `post` from `test/support/mcp.ts`), and asserts
   `result.isError === true` and the text starts with `MCP error -32602: `.
4. `src/pages/approach.astro`: add
   `import { IDS } from '../lib/platform-ids.mjs';` and use
   `id={IDS.intro}`, `id={IDS.gates}`, `id={IDS.stack}`.
5. `src/i18n/ui.ts`: add next to `nodeCluster` / `nodeSite`:
   `connectionDirection: { en: 'leads to', ru: 'ведёт к узлу:' },`.
   `src/components/PlatformBlocks.astro`: after the aria-hidden arrow add
   `<span class="visually-hidden"><Lang en={ui.connectionDirection.en} ru={ui.connectionDirection.ru} /> </span>`
   inside the `n === 1` branch. The arrow stays `aria-hidden`; visible
   rendering is unchanged because `.visually-hidden` is clipped to 1px and
   out of flow. The `data-field="from"` / `"to"` spans and the
   `connection-text` field are untouched, so `test/approach-platform.test.ts`
   still finds them.
6. `test/mcp-platform-tools.test.ts`: a test that reads
   `src/data/platform.json`, takes `architecture.components.length`, maps it
   through a fixed array of English number words (`['zero', 'one', ...,
   'twelve']`), and asserts the `portfolio_get_architecture` description from
   `tools/list` contains `the <word> platform projects`. Today that is
   `five`; adding a sixth component without touching the description fails
   the test. The description text is not changed.
7. Content: the first highlight of `mctl-gitops.en.md` becomes
   `- self-healing sync: Argo CD returns any drift to the state in Git`, of
   `mctl-gitops.ru.md`
   `- самовосстанавливающаяся синхронизация: Argo CD возвращает любое отклонение к состоянию в Git`.
   No number, in line with the metrics rule; MCP `portfolio_get_project`
   picks the new highlight up through the catalog build.

## Alternatives

- Finding 1, `Object.create(null)` for every `allowed` literal: fixes
  `constructor` and `toString` but not robustly (`__proto__` in an object
  literal still has special meaning) and spreads the fix over seven call
  sites. `Object.hasOwn` is the one-line change the issue names.
- Finding 1, reuse `has()` from `dispatch.mjs`: would add an import between
  worker modules for a builtin that already exists; dropped.
- Finding 3, remove `aria-hidden` from the arrow: screen readers read "→"
  inconsistently (some say "right arrow", some nothing) and never in Russian.
  Hidden text in a language pair is predictable and follows the existing
  `Details.astro` pattern.
- Finding 4, delete "five" from the description: changes a tools/list entry,
  forces edits to `test/mcp-tools.test.ts` and the pinned catalog bytes, and
  touches files the issue does not list. The test option is narrower.
- Finding 5, write "every three minutes": true today but a typed number in
  content, which `AGENTS.md` forbids, and it would go stale silently if the
  gitops value changes again.

## Platform impact

- No migration, no new dependency, no deployed-config change. The Worker
  gains no bytes beyond a few characters; bundle and cold-start budgets are
  unaffected.
- Behaviour change: MCP calls carrying an undeclared `constructor`,
  `toString` or `__proto__` argument key, accepted until now, are refused.
  This restores 0.1.63 behaviour and matches the published `inputSchema`
  (`additionalProperties: false`); no legitimate client sends such keys.
- The site's visible output is unchanged except the mctl-gitops card
  highlight on `/work/` and in the MCP catalog. Built HTML on `/approach/`
  gains one hidden span per connection.
- Risk: the frozen baseline might accept an own `__proto__` key, making the
  parity case contradict criterion 1. Mitigation: the case is explicit and
  fails loudly; see Open questions in requirements.md.
- Journal: this cycle's journal entry follows the normal DevLoop process; no
  manual intervention is planned.
