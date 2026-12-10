# Close the open review findings on the MCP tools and the Approach page (Q29)

## Context

The reviews of mctlhq/portfolio#243 (the three platform MCP tools) and
mctlhq/portfolio#246 (the platform sections on `/approach/`) left five small
findings open. Issue #248 asks for them to be closed with no new feature:

1. The strict input check in `worker/tools.mjs` (`check()`) tests
   `!allowed[key]`. That reads the prototype chain, so an extra key named
   `constructor` or `toString` (inherited from `Object.prototype`), or an own
   `__proto__` key produced by `JSON.parse`, is treated as declared and the
   call is accepted. The frozen 0.1.63 handler (zod `.strict()`) refuses them.
2. `src/pages/approach.astro` types the ids `approach-intro`, `gates` and
   `stack` as string literals, while the MCP catalog takes the same ids from
   `IDS` in `src/lib/platform-ids.mjs`. A rename in one place would break the
   `source_url` fragments the MCP returns.
3. In `src/components/PlatformBlocks.astro` each connection's arrow is
   `aria-hidden="true"`, so a screen reader hears two node names with no
   direction.
4. The description of `portfolio_get_architecture` says "the five platform
   projects", a count typed by hand that nothing ties to
   `platform.json` `architecture.components`.
5. The `mctl-gitops` project card says the sync runs every 60 seconds, but
   mctl-gitops `platform-gitops/argocd/values.yaml` sets
   `timeout.reconciliation: 180s`. A typed number in content also breaks the
   repository rule that every number on the site comes from
   `src/data/metrics.json`.

## User stories

- AS an MCP client author I WANT undeclared argument keys refused regardless
  of their name SO THAT the server behaves like the strict schema it publishes.
- AS the maintainer I WANT the Approach page and the MCP catalog to take their
  section ids from one module SO THAT a `source_url` cannot miss its target.
- AS a screen-reader user I WANT each architecture connection to say which way
  it points SO THAT I get the same information a sighted reader gets from the
  arrow.
- AS the maintainer I WANT the architecture tool description to fail a test
  when the project count drifts SO THAT the tool never states a wrong count.
- AS a reader of the Work page I WANT the mctl-gitops card to be true SO THAT
  the claims on the site can be checked against the platform.

## Acceptance criteria (EARS)

Finding 1 - strict input check

- WHEN a tool's arguments contain an own key that is not declared for that
  tool THE SYSTEM SHALL refuse the call with the existing
  `MCP error -32602: Input validation error: ...` tool error, deciding
  "declared" with `Object.hasOwn(allowed, key)` in `check()` in
  `worker/tools.mjs`.
- WHEN any of the seven tools (`portfolio_overview`,
  `portfolio_list_projects`, `portfolio_get_project`, `portfolio_metrics`,
  `portfolio_get_architecture`, `portfolio_get_devloop`,
  `portfolio_get_principles`) is called with otherwise valid arguments plus an
  own key named `constructor`, `toString` or `__proto__` THE SYSTEM SHALL
  refuse the call (`isError: true`, text starting `MCP error -32602: `).
- WHEN `test/mcp-parity.test.ts` runs THE SYSTEM SHALL include one case with
  an extra `constructor` key and one with an own `__proto__` key on
  `portfolio_metrics` (a 0.1.63 tool), and the dispatcher's answer SHALL
  match the frozen 0.1.63 handler's answer under the file's existing
  comparison rules.
- WHILE arguments contain only declared keys THE SYSTEM SHALL answer
  byte-identically to today (the existing parity and fixture tests stay
  green).

Finding 2 - Approach page ids

- THE SYSTEM SHALL render the `id` attributes of the intro paragraph and of
  the Gates and Stack `Details` blocks in `src/pages/approach.astro` from
  `IDS.intro`, `IDS.gates` and `IDS.stack` imported from
  `src/lib/platform-ids.mjs`.
- THE SYSTEM SHALL contain none of the string literals `'approach-intro'`,
  `"approach-intro"`, `"gates"`, `'gates'`, `"stack"` or `'stack'` as an id
  value in `src/pages/approach.astro`, and the built HTML SHALL carry the same
  ids as before (`approach-intro`, `gates`, `stack`).

Finding 3 - connection direction for screen readers

- WHEN a screen reader reads a connection in the architecture list THE SYSTEM
  SHALL announce, between the two ends, visually hidden text in an `.l.en` /
  `.l.ru` pair: EN `leads to`, RU `ведёт к узлу:`.
- THE SYSTEM SHALL keep the visible arrow ` → ` with `aria-hidden="true"`
  and add the hidden text in a `span.visually-hidden`, so the visible page
  does not change.
- THE SYSTEM SHALL hold that copy in `src/i18n/ui.ts` as
  `connectionDirection: { en: 'leads to', ru: 'ведёт к узлу:' }`.

Finding 4 - architecture description count

- WHEN `npm test` runs THE SYSTEM SHALL fail a test in
  `test/mcp-platform-tools.test.ts` if the English number word in the
  `portfolio_get_architecture` description (the word before
  `platform projects`) does not name
  `platform.json` `architecture.components.length`.
- THE SYSTEM SHALL leave the `portfolio_get_architecture` description text
  unchanged, and the four 0.1.63 tool entries in `tools/list` SHALL stay
  byte-identical to `test/fixtures/mcp-0.1.63/tools-list.json`.

Finding 5 - mctl-gitops card

- THE SYSTEM SHALL replace the first highlight of
  `src/content/projects/mctl-gitops.en.md` with, character for character:
  `- self-healing sync: Argo CD returns any drift to the state in Git`
- THE SYSTEM SHALL replace the first highlight of
  `src/content/projects/mctl-gitops.ru.md` with, character for character:
  `- самовосстанавливающаяся синхронизация: Argo CD возвращает любое отклонение к состоянию в Git`
- THE SYSTEM SHALL keep the other three highlights and the front matter of
  both files unchanged.

Finding 6 - budgets

- WHEN `npm test` runs THE SYSTEM SHALL pass `test/check-worker-bundle.test.ts`
  and `test/mcp-cold-start.test.ts` (the #237 bundle-size and cold-start
  checks) unchanged.
- THE SYSTEM SHALL add no dependency to `package.json` for `worker/` and no
  new `import` to any file under `worker/`.

## Out of scope

- New tools, resources, an MCP App, discovery files.
- Any other copy on `/approach/` or `/work/`, including the other three
  mctl-gitops highlights and the `portfolio_get_devloop` description.
- Changing any tool description, `inputSchema` or `outputSchema`.
- Changing `timeout.reconciliation` or anything else in mctl-gitops.

## Open questions

- Card wording (finding 5): the issue leaves the EN and RU copy to the owner
  at approval. The proposed text drops the interval instead of writing
  "every three minutes", because a typed number in content breaks the
  repository rule that every number comes from `src/data/metrics.json`.
  If the owner prefers a different wording, edit the two lines above before
  approving.
- Screen-reader copy (finding 3): the issue supplies no copy. The RU text
  ends in `узлу:` so the following node name stays in the nominative case
  (`кластер`, `этот сайт`, `mctl-agents`) without per-node declension. The
  owner should confirm both strings at approval.
- Finding 4 offers two options; this proposal takes the test, not a rewrite of
  the description, because a rewrite would also force edits to
  `test/mcp-tools.test.ts` and the generated tools/list bytes, which the
  issue's file list does not name. If the owner prefers removing the number,
  that is a one-line change plus those two test files.
- The parity cases assume the frozen 0.1.63 zod `.strict()` handler refuses
  both an extra `constructor` key and an own `__proto__` key (zod 4.6.7
  checks every enumerable key against the shape). This could not be run here
  (no `node_modules` in the investigation clone). If the baseline accepts
  `__proto__`, the parity case would expect acceptance while criterion 1
  requires refusal; the implementer keeps both assertions as written and
  does not weaken either, so the failing build makes the conflict visible
  to the reviewer.
