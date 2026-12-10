# Design: issue-238-q28-the-mcp-answers-how-the-platform-is

## Current state

The repository is at `main` `ccb4fb4` (package version 0.1.64). Issue #237
closed at 2026-12-07T14:09:17Z, so this cycle's precondition holds.

### Worker request path (after #237)

- `worker/tools.mjs` holds:
  - `SERVER_NAME`;
  - `INSTRUCTIONS`, a template string;
  - `DESCRIPTIONS`, for the four tools;
  - a strict hand-written `check(args, allowed)` validator;
  - `TOOLS`, which maps each name to `{ validate, run }`. Its insertion order
    is the order `tools/list` reports.

  Payloads come only from the catalog through `ok(payload)` in
  `worker/result.mjs`. That module also exports `READ_ONLY`.
- `worker/dispatch.mjs` answers JSON-RPC without the SDK. It splices in
  strings recorded at build time from `worker/generated/protocol.mjs`:
  `TOOLS_LIST_RESULT`, `INSTRUCTIONS` and `INIT_CAPABILITIES`.
- `scripts/mcp-tool-schemas.mjs` is build-only. It holds the zod input and
  output schemas, and `registerToolDefinitions(server)` registers them on a
  real `McpServer`. `buildProtocol()` in `scripts/build-mcp-catalog.mjs`
  records what the SDK answers.

### Catalog

`buildCatalog({ root })` in `scripts/build-mcp-catalog.mjs` reads:

- `package.json`;
- `src/data/metrics.json`;
- `src/i18n/ui.ts`, imported by URL (Node type-stripping);
- `src/content/projects/*.{en,ru}.md`, validated strictly by `parseProject`.

It writes canonical, sorted-key JSON (`serialise`) and its SHA-256. It runs as
`npm run catalog` inside `prebuild`, before `npm test` and `astro build`.
Today the catalog has `release`, `overview`, `projects` and `metrics`, and
nothing from `/approach/`.

### Approach page

`src/pages/approach.astro` renders, in this order:

1. `h1`;
2. `p.subline` from `ui.approachIntro`, with no id;
3. `<figure class="cycle"><CycleDiagram/>`;
4. three `<Details>`:
   - Gates: `ui.detailsGatesItems`, four items, open;
   - Numbers: from `metrics.json`;
   - Proven open source: `ui.detailsStackItems`, thirteen items, built from
     `RUN_ITEMS_*` and `STACK_EXTRA`.

The lists are rendered twice, as `ul.l.en` and `ul.l.ru`.
`src/components/Details.astro` takes no `id` prop.

`src/components/CycleDiagram.astro` hard-codes
`const GATE = [false, false, false, true, false, true, false, false, false, false];`
and labels its nodes from `ui.cycleNodes.en/ru`, ten names each.
`ui.cycleDesc` names Approve and Review gate as the two gates in prose.

### Project cards and tests

`src/components/ProjectCard.astro:37` renders `<article id={slug}>`. That is
the target of `page_url` `https://dmitriimashkov.com/work/#<slug>`. The five
`group: platform` projects are `mctl-api` (order 1), `mctl-gitops` (2),
`mctl-agents` (3), `mctl-portal` (4) and `mctl-design` (5). None is
`private: true`. The relations between them exist only as highlight
sentences inside the cards.

Tests that pin today's protocol shape:

- `test/mcp-fixtures.test.ts` asserts that
  `TOOLS_LIST_RESULT === fixture('tools-list.json')` and that the
  `initialize` result equals the fixture apart from the version.
- `test/mcp-parity.test.ts` compares against the frozen handler in
  `test/support/mcp-baseline-0.1.63/`, including byte-identical `tools/list`
  bodies.
- `test/mcp-size.test.ts` enforces the 64 KiB cap.
- `test/llms-txt.test.ts` pins `public/llms.txt` verbatim.
- `test/approach.test.ts` asserts exactly three `<Details` on the page and
  ten `ui.cycleNodes`.

### Deployed state checked

- `mctl_get_service_status(team=labs, service=portfolio)`: Argo CD app
  `labs-portfolio` is Synced and Healthy, updated at 2026-12-07T14:42:15Z,
  `imageTag` 0.1.64, `componentType` base-service, port 80.
- `$MCTL_GITOPS_ROOT/services/labs/portfolio/values.yaml`: `tag: "0.1.64"`.
  Tenant `labs` matches the colophon chain item.
- `worker/wrangler.json`: Worker `portfolio-mcp`, rate-limit binding
  `MCP_RATE_LIMITER` (60 per 60 s). The live Worker version was not observed;
  this run has no Cloudflare read tool. See Open questions in
  requirements.md.
- `gh issue view 237`: CLOSED at 2026-12-07T14:09:17Z.

### Copy verification (evidence per line)

Sources used:

- this repository at `main`;
- `$MCTL_GITOPS_ROOT` (mctl-gitops `platform-gitops/`, last change to
  `argocd/values.yaml` at `df017b9`, 2026-12-07);
- `mctlhq/mctl-gitops` `.github/workflows/release-deploy.yaml`, read through
  `gh api`;
- the operation descriptions of the mctl-api MCP server this run is
  connected to.

Steps:

1. Issue (human). Verified by the "Issue contract" section of `AGENTS.md`
   (goal, files, acceptance criteria, out-of-scope).
2. Investigate (agent `investigator`). Verified: this run works on "a fresh,
   read-only clone", and the `mctl_trigger_issue` description says the
   investigator "clones the target repo read-only". The issue text was
   reworded so the record names what the step leaves behind.
3. Proposal (agent `investigator`). Verified: the proposal is written under
   `platform-gitops/agents-state/<service>/proposals/<slug>/` in
   mctl-gitops (this run's `$PROPOSAL_DIR`). The `mctl-agents` card says
   "proposals stored as git state".
4. Approve (human). Verified: the `mctl_approve_dev_loop` and
   `mctl_get_dev_loop_approval` descriptions say a DevLoop approval is
   decided on the DevLoop decide page, with a fresh sign-in, and reaches the
   run as the durable Temporal "approve" signal. The second item of
   `ui.detailsGatesItems` says the same.
5. Implement (agent `implementer`). Verified by `AGENTS.md` ("The implementer
   never sees the issue; it reads only the proposal") and the first gates
   item.
6. Review gate (automation). Verified: `.github/workflows/claude-review.yml`
   runs on `pull_request` `opened`, `reopened`, `synchronize` and
   `ready_for_review`, so it reviews each new head. The third gates item
   says high-severity findings block the merge.
7. Shepherd merge (agent `shepherd`). Verified: the `mctl_trigger_shepherd`
   description says it merges "with --match-head-commit". The fourth gates
   item says main accepts merge commits only.
8. Release (automation). Verified for this repository by
   `.github/workflows/release-please.yml` and the colophon chain item
   "Release: release-please". Other repositories were not checked; the
   approach page describes this site's cycle.
9. Deploy (automation). **Corrected.** `release-please.yml` lines 126-168
   generate an App token and run
   `gh workflow run release-deploy.yaml --repo mctlhq/mctl-gitops`.
   `release-deploy.yaml` builds the image and commits
   `chore: bump ${TEAM}/${SERVICE} to ${NEW_TAG}` to mctl-gitops. It reads
   mctl-api's release ledger as a gate, but mctl-api does not start it, so
   the issue's "a workflow that mctl-api started" is not true for release
   deploys. ArgoCD syncs the change: the colophon chain item says this, and
   `labs-portfolio` is Synced.
10. Monitor (automation). Reworded to what `docs/journal.md` states: "Record
    `deployed_at` only when separate deployment evidence is available". No
    single platform record of observation for release deploys was found.

Connections:

1. `mctl-api -> mctl-agents`. Verified: `mctl_trigger_issue` with
   `use_temporal` starts a DevLoopWorkflow, and `mctl_approve_dev_loop` sends
   the approve signal. The `mctl-agents` card describes the durable Temporal
   workflows.
2. `mctl-agents -> mctl-gitops`. Verified by
   `agents-state/<service>/proposals/<slug>/.status.yaml` (the
   `mctl_trigger_approve` description) and the card highlight "proposals
   stored as git state".
3. `mctl-api -> mctl-gitops`. **Narrowed** to the card's own claim, "writes
   never touch the cluster directly — they submit Argo Workflows that commit
   to the GitOps repository". mctl-api also holds an Argo CD API account
   (`accounts.mctl-api: apiKey` in `argocd/values.yaml`), so the issue's
   absolute "never writes to the cluster" was not kept.
4. `mctl-gitops -> cluster`. **Corrected.** Self-heal is verified:
   `selfHeal: true` in `bootstrap/templates/bootstrap/applicationset-*.yaml`
   and `root-app.yaml`. k3s is in the card stack. But
   `argocd/values.yaml:46` sets `timeout.reconciliation: 180s`, so
   "60-second sync" was dropped.
5. `mctl-portal -> cluster`. Verified by the card highlight "multi-tenancy,
   ... live Kubernetes resource views".
6. `mctl-design -> site`. Verified by the card highlight "this site vendors
   the design system" and `AGENTS.md` ("`@mctlhq/css` 0.5.0 ... vendored at
   build time").

## Proposed solution

### 1. One source: `src/data/platform.json` (new)

```json
{
  "devloop": {
    "steps": [
      { "key": "issue", "gate": false, "actor": "human",
        "record": { "en": "...", "ru": "..." } },
      { "key": "investigate", "gate": false, "actor": "agent", "actor_name": "investigator",
        "record": { "en": "...", "ru": "..." } }
    ]
  },
  "architecture": {
    "components": ["mctl-api", "mctl-gitops", "mctl-agents", "mctl-portal", "mctl-design"],
    "connections": [
      { "from": "mctl-api", "to": "mctl-agents", "text": { "en": "...", "ru": "..." } }
    ]
  }
}
```

The file holds exactly the ten steps and six connections, with the copy from
requirements.md character for character. Step names are not duplicated: the
name of step `i` is `ui.cycleNodes[lang][i]`, so the diagram, the new list
and the tool share one name source. Each gate flag lives only in
`platform.json`.

### 2. Validation: `scripts/platform-data.mjs` (new, build-only, pure)

This module exports `validatePlatform(data, { cycleNodes, projects })`. It
throws `build-platform-data: <path>: <message>` on any of these:

- an unknown key at any level;
- `steps.length !== 10` or `cycleNodes.en/ru.length !== 10`;
- a `key` that does not match `^[a-z0-9-]+$` or is not unique;
- a `gate` that is not boolean;
- an `actor` that is not one of `human`, `agent` or `automation`;
- `actor_name` present when the actor is not `agent`, or missing or blank
  when it is;
- a bilingual pair with a missing, non-string or whitespace-only `en` or
  `ru`;
- a component that is not a known slug with `group: platform`;
- a component or connection that names a `private: true` project;
- a `from` or `to` outside the component slugs plus `cluster` and `site`;
- `from === to`;
- a duplicate `from`/`to` pair.

The module also exports pure helpers that both sides use, so the URLs cannot
drift:

- `stepId(key)` returns `devloop-<key>`;
- `connectionId(c)` returns `connection-<from>-<to>`;
- the `id` constants `approach-intro`, `gates`, `stack`, `devloop-steps` and
  `architecture`.

### 3. Catalog: `scripts/build-mcp-catalog.mjs`

`buildCatalog` reads `src/data/platform.json` and validates it with the
projects already parsed and `ui.cycleNodes`. It then adds two keys. The rest
of the catalog is unchanged, and canonical serialisation keeps it
deterministic.

```
approach: {
  intro:  { text: {en,ru}, source_url: SITE/approach/#approach-intro },
  steps:  [{ name:{en,ru}, gate, actor, actor_name?, record:{en,ru}, source_url: SITE/approach/#devloop-<key> }],
  gates:  [{ text:{en,ru}, source_url: SITE/approach/#gates }],   // zip of ui.detailsGatesItems.en/ru
  stack:  [{ text:{en,ru}, source_url: SITE/approach/#stack }],   // zip of ui.detailsStackItems.en/ru
},
platform: {
  components:  [{ slug, role:{en,ru} /* = project.summary */, page_url /* = project.page_url */ }],
  connections: [{ from, to, text:{en,ru}, source_url: SITE/approach/#connection-<from>-<to> }],
}
```

A validation failure throws, so `npm run catalog` fails and `prebuild` fails
the build (R10). Mismatched lengths of `detailsGatesItems.en/ru` or
`detailsStackItems.en/ru` also throw.

### 4. Worker: `worker/tools.mjs`

Three entries are added to `TOOLS` after `portfolio_metrics`, in the order
`portfolio_get_architecture`, `portfolio_get_devloop`,
`portfolio_get_principles`. Each one:

- has `validate: (args) => check(args ?? {}, { lang: true })`;
- has a `run` that only picks `en`/`ru` from the catalog (`pick`), with no
  new prose and no new imports;
- omits `actor_name` when absent; it is never `null`.

`DESCRIPTIONS` gains the three texts of R15. `INSTRUCTIONS` gains the
paragraph quoted in R14, between the `portfolio_metrics` paragraph and the
"This is how the author..." paragraph. The four existing descriptions and
`run` functions do not change, so their `tools/list` entries and results stay
byte-identical.

### 5. Schemas: `scripts/mcp-tool-schemas.mjs`

Three `server.registerTool` calls are added after `portfolio_metrics`, each
with `inputSchema: z.object({ lang }).strict()`, an `outputSchema` and
`annotations: READ_ONLY`:

```
const sourced = z.object({ text: z.string(), source_url: z.string() });
portfolio_get_architecture: z.object({
  components: z.array(z.object({ slug: z.string(), role: z.string(), page_url: z.string() })),
  connections: z.array(z.object({ from: z.string(), to: z.string(), text: z.string(), source_url: z.string() })),
})
portfolio_get_devloop: z.object({
  intro: sourced,
  steps: z.array(z.object({
    name: z.string(), gate: z.boolean(),
    actor: z.enum(['human', 'agent', 'automation']),
    actor_name: z.string().optional(),
    record: z.string(), source_url: z.string(),
  })),
})
portfolio_get_principles: z.object({ gates: z.array(sourced), stack: z.array(sourced) })
```

`buildProtocol()` records them once at build time. Nothing new reaches the
Worker bundle except the larger `TOOLS_LIST_RESULT` string and three small
functions.

### 6. Page

**`src/components/Details.astro`** gets an optional `id` prop, rendered on
`<details>`.

**`src/components/CycleDiagram.astro`** imports `platform.json` and replaces
the constant with
`const GATE = platform.devloop.steps.map((s) => s.gate);`. Nothing else
changes.

**`src/components/PlatformBlocks.astro`** is new and has no props. It
imports `platform.json`, `ui` and the id helpers, and renders:

```
<section id="devloop-steps" aria-labelledby="devloop-steps-title">
  <h2 id="devloop-steps-title"><Lang devloopStepsHeading/></h2>
  <p><Lang devloopStepsLead/></p>
  <ol class="devloop-steps">
    <li id="devloop-<key>" data-step="<key>">
      <span data-field="name"><Lang cycleNodes[i]/></span>
      {gate && <span data-field="gate"><Lang gateMark/></span>}
      <span data-field="actor"><Lang actorHuman|actorAgent|actorAutomation/></span>
      {actor_name && <code data-field="actor_name">{actor_name}</code>}
      <span data-field="record"><Lang record/></span>
    </li> ...
  </ol>
</section>
<section id="architecture" aria-labelledby="architecture-title">
  <h2 id="architecture-title"><Lang architectureHeading/></h2>
  <p><Lang architectureLead/></p>
  <ul class="connections">
    <li id="connection-<from>-<to>" data-from data-to>
      <span data-field="from">{slug ? <a href="/work/#slug">slug</a> : <Lang nodeCluster|nodeSite/>}</span>
      → <span data-field="to">…</span>
      <span data-field="text"><Lang text/></span>
    </li> ...
  </ul>
</section>
```

The arrow and the separators are `aria-hidden`. Project slugs stay
untranslated because they are identifiers. The styling is a few rules in
`src/styles/site.css` that reuse existing tokens only, with no new colours.
`test/check-contrast` therefore stays green.

**`src/pages/approach.astro`** makes these changes:

- the intro `p.subline` gets `id="approach-intro"`;
- `<PlatformBlocks />` is inserted after the figure;
- the Gates `<Details>` gets `id="gates"`;
- the stack `<Details>` gets `id="stack"`.

There are still exactly three `<Details` (the test is unchanged), and no
`<script>`.

**`src/i18n/ui.ts`** gains the ten keys of the requirements copy table.

### 7. `public/llms.txt` and its test

Only the MCP paragraph changes, as quoted in requirements.md.
`test/llms-txt.test.ts` `EXPECTED` is updated to match.

### 8. Tests

- **`test/mcp-fixtures.test.ts`**
  - For `tools/list`, the fixture stays unchanged and is the 0.1.63 truth. The
    test asserts that `TOOLS_LIST_RESULT` starts with the fixture text minus
    its closing `]}`, followed by `,`. That proves the first four tool
    objects are byte-identical and in place. It also asserts that the tool
    names are exactly the seven, in order.
  - For `initialize`, the result is compared with the fixture after both the
    version and `instructions` are neutralised. `instructions` is asserted to
    equal the R14 text.
- **`test/mcp-parity.test.ts`** keeps the byte-identical comparison for every
  case except `tools/list` and `initialize`. Those two are covered by the
  fixture test above.
- **`test/mcp-platform-data.test.ts`** (new) runs `validatePlatform` against
  mutated copies. Each mutation must throw:
  - a blank `ru`;
  - a missing `en`;
  - a whitespace-only text;
  - nine steps;
  - an unknown actor;
  - `actor_name` on a human step;
  - a `from` of `nope`;
  - a connection to a project made `private: true`;
  - a component from `group: product`;
  - a duplicate pair;
  - an unknown key.

  The real file must pass.
- **`test/mcp-platform-tools.test.ts`** (new) uses the official SDK client
  over the in-process handler, the same harness as `test/mcp-client.test.ts`.
  For each new tool and each of `en`, `ru` and no `lang`, it checks:
  - the result validates against `outputSchema` (`@cfworker/json-schema`);
  - `steps.map(s => s.name)` deep-equals `ui.cycleNodes[lang]`;
  - the indices with `gate: true` deep-equal the indices
    `CycleDiagram.astro` draws as `is-gate`, read from the built
    `dist/approach/index.html`;
  - the gate step names are exactly the two named in `ui.cycleDesc.en`;
  - every `from` and `to` is a catalog slug, `cluster` or `site`;
  - the components are the five platform slugs in `portfolio_list_projects`
    order.

  It also checks that a bad `lang` or an extra key gives `isError`.
- **`test/approach-platform.test.ts`** (new, needs `dist/`; skipped with a
  clear message when `dist/` is absent, like the existing dist tests) parses
  `dist/approach/index.html`. For both languages and every result it checks:
  - each `source_url` fragment is an existing `id` attribute;
  - each `page_url` fragment exists in `dist/work/index.html`.

  It compares page text with tool text:
  - the intro with `#approach-intro .l.<lang>`;
  - each step's name, actor label, actor_name and record with the
    `[data-field]` spans in `#devloop-<key>`;
  - each connection text with `#connection-… [data-field=text] .l.<lang>`;
  - each gate and stack item with the `li` of `#gates ul.l.<lang>` and
    `#stack ul.l.<lang>`.

  It also asserts that `dist/` contains no `.js` file and that
  `dist/approach/index.html` contains no `<script` beyond the existing inline
  preference script.

  Check how existing `dist` tests run in CI (`build.yml`) before choosing:
  either wire this into the post-build step or add it to `npm test` with the
  dist guard. If it is added to `npm test`, it must not break `prebuild`,
  which runs before `dist/` exists.
- **`test/mcp-size.test.ts`** adds the three tools in both languages to the
  64 KiB loop.
- **`test/approach.test.ts`** gains a test that `CycleDiagram.astro` contains
  no literal `GATE = [` array and imports `platform.json`.
- **`test/llms-txt.test.ts`** gets the new `EXPECTED`. The existing
  `scripts/check-dist.mjs` and dist tests keep checking that `dist/llms.txt`
  is copied.
- **Unchanged and must still pass:** `test/mcp-cold-start.test.ts`,
  `test/check-worker-bundle.test.ts`, `test/mcp-catalog.test.ts` (the digest
  equals the SHA-256 of `public/mcp-catalog.json`), and
  `test/mcp-catalog-bytes.test.ts`.

Every new test file is added to the `test` script in `package.json`.

## Alternatives

1. **Move the step names and gates entirely into `platform.json` and delete
   `ui.cycleNodes`.** This was dropped. `ui.cycleNodes` is used by
   `test/approach.test.ts` and `test/cycle-diagram.test.ts` (label-fit
   checks), and `ui.cycleDesc` prose names the steps. Keeping the names in
   `ui.ts` and the per-step facts in `platform.json` still gives one source
   per fact: names from `ui.cycleNodes`, gates from `platform.json`. That is
   what AC6 asks.
2. **Keep the new copy in `src/i18n/ui.ts` like every other string.** This
   was dropped because the issue names `src/data/platform.json` as the single
   source, and structured records (actor, gate, from/to) do not fit the
   flat `{en, ru}` dictionary. `ui.ts` still holds the short labels and
   headings, so the existing EN/RU parity checks over `ui` cover them.
3. **Give components new "role" prose.** This was dropped because the issue
   supplied none, and new prose would need its own verification. The card
   `summary` is already published on the card that `page_url` points at, so
   `role` cannot say anything the card does not.
4. **Per-item ids for gates and stack items.** This was dropped. The lists
   are rendered twice (`ul.l.en`, `ul.l.ru`), and per-item ids would either
   duplicate or need a markup rewrite of blocks this cycle does not own.
   Section ids (`#gates`, `#stack`) satisfy "the id exists in the built
   page".

## Platform impact

- **Migrations:** none. There is no runtime state. The Worker redeploys from
  the release tag like every release (ADR-0007). nginx, the image, CSP and
  routes are unchanged.
- **Backward compatibility:** the four existing tools are byte-identical in
  `tools/list` and in their results. The `initialize` `instructions` change
  by one paragraph. Clients that cache `tools/list` see three more tools.
  `content_digest` changes because the catalog grows. That is expected, and
  the post-release digest check compares against the newly published
  `/mcp-catalog.json`.
- **Resources:**
  - The catalog grows by roughly 10-15 KB (thirteen stack items, four gate
    items and ten steps, in two languages).
  - `TOOLS_LIST_RESULT` grows by roughly 3 KB.
  - The bundle stays far below the 150 KiB limit; it was 39.19 KiB after
    #237.
  - Catalog parsing is lazy and once per isolate, so cold-start cost grows
    marginally. `test/mcp-cold-start.test.ts` (new handler at most a third of
    0.1.63) guards it.
  - No new dependency enters `worker/`.
- **Risks and mitigations:**
  - The site and the MCP could drift. The single file, shared id helpers,
    and the text-equality and id-existence tests over the built page prevent
    that.
  - Inaccurate copy is the main risk for a page whose purpose is to be
    checkable. Each line has evidence above. Two lines were corrected, and
    the remaining doubts are listed as open questions for the owner at
    approval.
  - The `mctl-gitops` card's "60 seconds" now visibly disagrees with
    connection 4's wording. This is recorded as an open question; fixing the
    card needs a follow-up issue.
  - `#stack` targets a closed disclosure; see the open question.
- **Bootstrap boundary:** every changed file is implementer-owned. No
  reserved workflow is touched.
