# Design: issue-294-q40-drift-cleanup-minio-is-gone-ignore-l

## Current state

- `src/i18n/ui.ts` declares `RUN_ITEMS_EN` / `RUN_ITEMS_RU` (9 items each) and `STACK_EXTRA` (4 items). `detailsRunItems` and `detailsStackItems` are built from these, so they are one source. Index 3 is `'CloudNativePG, Valkey and MinIO'` / `'CloudNativePG, Valkey и MinIO'`. The strings render on `src/pages/index.astro` ("What I run") and `src/pages/approach.astro` ("Proven open source"). `scripts/build-mcp-catalog.mjs` copies them into the MCP catalog (`stack: zip('detailsStackItems', ...)`), so the MCP `stack` answer repeats them at build time. `public/llms.txt` does not list stack items and does not mention MinIO today.
- `src/data/stack-evidence.json` has 13 items, each with `item`, `evidence` (repo and path) and `covers` (bootstrap component names), plus `ignored_components`. The item "CloudNativePG, Valkey and MinIO" carries the evidence `platform-gitops/bootstrap/templates/data/minio.yaml` and covers `minio`.
- `scripts/org-drift.mjs` exports `IGNORED_REPOS` (line 30). It contains `'mctl-rule'` with no comment. `computeDrift` (line 65) has four checks:
  - Uncarded repos: org repos that are not archived, have no card and are not ignored.
  - Stale cards.
  - Missing evidence: evidence results that are `absent`.
  - Candidate components: bootstrap file stems in `BOOTSTRAP_DIRS` that are neither in any `covers` nor in `ignored_components`.
- `test/org-drift.test.ts` pins these lists:
  - `EXPECTED` (line 25) is the full `stack-evidence.json` and must equal `ui.detailsStackItems.en` in order.
  - `'IGNORED_REPOS is the specified list'` (line 352).
  - The dated snapshots `LIVE_ORG_2026_10_03` (which includes `repo('mctl-rule', { private: true })`) and `LIVE_BOOTSTRAP` (which includes `minio`), plus `LIVE_BOOTSTRAP_2026_10_04`.
  - `liveFixture()` and the tests built on it:
    - "over the 2026-10-03 organisation the only drift is ..."
    - "removing ${name} from IGNORED_REPOS ..." over `SECTION_C`
    - "removing valkey/minio/otel-collector from covers ..."
    - the vault-human-auth-iac pair of tests
    - "removing forgejo/zitadel/reflector from ignored_components ..."

  After this change, those snapshot tests fail as written: `minio` becomes a candidate and `mctl-rule` becomes uncarded. They have to be rebased onto a current snapshot.
- `test/ui.test.ts:294` ("Q20: run and stack items name Valkey, MinIO and OpenTelemetry ...") and `test/approach.test.ts:118-120` pin the MinIO wording.
- `test/projects.test.ts:240` defines `REMOVED_SLUGS`: `mctl-agent`, `mctl-pairdesk`, `pfeifenpatenschaft-backend`, `mctl-openclaw` and one more. It fails on any word-bounded literal of these anywhere under `src/` or `test/`, except `src/data/metrics.json`. `scripts/` is not scanned, so `scripts/org-drift.mjs` may hold these names literally, as it already does for `'mctl-pairdesk'`. Tests and the journal entry may not.
- `test/fixtures/mcp-0.1.68/` and `test/fixtures/mcp-0.1.74/` are recorded responses of past releases (written by `scripts/record-mcp-fixtures.mjs --current`) and contain "MinIO". They are history, read by the compatibility tests, and are not answers of the current server.
- Journal schema: `src/content.config.ts` (`journalSchema`) and `src/lib/journal.ts`. `status: in_progress` forbids `release`, `released_at` and `deployed_at`, and at most one entry may be `in_progress`. The previous entry, `2026-12-10-q39-resume-build-guards-and-pin-tests.md`, is `complete`, so this cycle may add one `in_progress` entry.

Deployed state checked:
- `$MCTL_GITOPS_ROOT/bootstrap/templates/{core-infra,data,observability}` (the mctl-gitops checkout, 2026-12-10):
  - core-infra: argo-rollouts, argo-workflows-config, argo-workflows, cert-manager-dns01, cnpg-rbac, descheduler, external-secrets, image-prune, local-path-provisioner, reflector, traefik-origin-cert, traefik-origin-pull, vault-auto-unseal, vault-backup, vault-human-auth-iac, vault-netpol, vault, zitadel
  - data: cloudnative-pg, forgejo, plugin-barman-cloud, shared-pg, temporal-web, temporal, valkey
  - observability: academy-postgres-datasource, eval-candidates, eval-namespace, grafana-iac, loki-datasource, loki, monitoring-externalsecret, monitoring, obi-spike, otel-collector, promtail-podscrape, tempo-datasource, tracing, traefik-podscrape

  `minio.yaml` is absent. The eight uncovered components are exactly the issue's table.
- `$MCTL_GITOPS_ROOT/{infra-components/data/cnpg,argocd,argo-workflows,backstage}` exist, so the remaining `platform-gitops/...` evidence paths are present. The `infrastructure/...` evidence paths (k3s, cloudflare) are outside this checkout and were not observed here. The 2026-12-06 drift report lists only `minio.yaml` as missing.
- `gh repo list mctlhq --json name,isArchived,isPrivate,isFork` (2026-12-10):
  - non-archived: portfolio, mctl-gitops, mctl-telegram, projects-mcp (private), mctl-api, mctl-academy, mctl-agents, mctl-alice, mctl-web, mctl-portal, mctl-claude-remote, .github, mctl-getmatch, newton-mcp-gateway, seerrsense, mctl-support (private), mctl-loyalty, mctl-agent, pfeifenpatenschaft-backend (private, no longer archived), mctl-pairdesk, mctl-design, mctl-docs, mctl-glovo, mctl-coolify-mcp, mctl-rules (private), bridge-step0-sandbox
  - archived: mctl-openclaw (fork), mctl-mcp, mctl-trading-data
- Cards (`repo:` in `src/content/projects/*.en.md`): mctl-academy, mctl-agents, mctl-api, mctl-design, mctl-gitops, mctl-loyalty, mctl-portal, mctl-telegram, seerrsense.

  Org repos minus cards minus the new `IGNORED_REPOS` gives exactly mctl-agent, mctl-coolify-mcp, mctl-getmatch and mctl-glovo.
- `gh issue view 134`: the 2026-12-06 report, as summarised in requirements.md Context. `gh issue view 293`: CLOSED, so the issue's ordering precondition holds. `gh issue view 294`: created 2026-12-10T20:23:58Z.
- No mctl MCP call was needed. This cycle changes no deployed configuration, only site content that ships through the normal release.

## Proposed solution

### 1. Stack item wording (`src/i18n/ui.ts`)
Replace index 3:
- `RUN_ITEMS_EN[3]`: `'CloudNativePG and Valkey'`
- `RUN_ITEMS_RU[3]`: `'CloudNativePG и Valkey'`

Nothing else in `ui.ts` changes. Because `detailsRunItems` and `detailsStackItems` derive from these arrays, both pages and the MCP catalog follow automatically.

### 2. Evidence (`src/data/stack-evidence.json`)
Keep the file's one-item-per-line layout. Changes:
- Item 3:
  - `"item": "CloudNativePG and Valkey"`
  - evidence: drop the `minio.yaml` object
  - covers: `["cloudnative-pg", "cnpg-rbac", "shared-pg", "valkey", "plugin-barman-cloud"]`
- "VictoriaMetrics, Grafana, Loki and OpenTelemetry": append `"grafana-iac", "tempo-datasource", "tracing"` to `covers`.
- "Traefik and cert-manager": append `"cert-manager-dns01", "traefik-podscrape"` to `covers`.
- `ignored_components`: append `"descheduler", "obi-spike"`.

No evidence path is added. The issue asks only for the `plugin-barman-cloud` component, and adding paths would widen the evidence check beyond the issue.

### 3. `IGNORED_REPOS` (`scripts/org-drift.mjs`)
```js
export const IGNORED_REPOS = [
  '.github',
  'portfolio',
  'mctl-rules', // private, internal rules
  'mctl-web', // ...unchanged
  'mctl-docs', // ...unchanged
  'mctl-claude-remote', // ...unchanged
  'mctl-alice', // ...unchanged
  'projects-mcp', // ...unchanged
  'newton-mcp-gateway', // ...unchanged
  'mctl-pairdesk', // ...unchanged
  'bridge-step0-sandbox', // throwaway sandbox, no real code
  'mctl-support', // private
  'pfeifenpatenschaft-backend', // private client work
];
```
"...unchanged" means the existing comment stays exactly as it is. `scripts/` is outside the removed-slug scan, so the literal is allowed here. No logic in `org-drift.mjs` changes.

### 4. Tests
- `test/ui.test.ts`: rename the Q20 test to "run and stack items name CloudNativePG and Valkey, and OpenTelemetry, at indices 3 and 4" and change `en3` / `ru3` to the new strings. Add a test that no `detailsRunItems` or `detailsStackItems` string, in either language, matches `/minio/i`.
- `test/approach.test.ts:118,120`: the new strings.
- `test/org-drift.test.ts`:
  - `EXPECTED`: the new content per R3, R4 and R5. Extend the comment above `ignored_components`: "descheduler: cluster housekeeping, not named on the page. obi-spike: an eBPF instrumentation spike, not a showcase item."
  - Add a test that the raw `stack-evidence.json` text does not match `/minio/i`.
  - `'IGNORED_REPOS is the specified list'`: the R6 list. Use `S_PAIRDESK` and `S_BACKEND` for the removed slugs. `'mctl-rules'`, `'mctl-support'` and `'bridge-step0-sandbox'` are not removed slugs and may be literal.
  - New snapshots, with a comment naming their source and date:
    - `LIVE_ORG_2026_12_10`: the `gh repo list mctlhq` result above. Use `S_AGENT`, `S_PAIRDESK`, `S_BACKEND` and `S_OPENCLAW` for removed slugs, and keep `private`, `archived` and `fork` as observed.
    - `LIVE_BOOTSTRAP_2026_12_10`: the bootstrap listing above.
  - Repoint `liveFixture()`'s defaults to the 2026-12-10 snapshots.
  - Replace "over the 2026-10-03 organisation the only drift is ..." with "over the 2026-12-10 organisation and bootstrap listing the only drift is the four repositories awaiting their cards". It asserts the `uncardedRepos` order `S_AGENT`, `'mctl-coolify-mcp'`, `'mctl-getmatch'`, `'mctl-glovo'` with every other section empty (R8).
  - Delete `LIVE_ORG_2026_10_03`, `LIVE_BOOTSTRAP` and `LIVE_BOOTSTRAP_2026_10_04`, since nothing references them after the rebase. Rewrite the vault-human-auth-iac pair over the 2026-12-10 listing, which contains it.
  - `SECTION_C` gains `'bridge-step0-sandbox'`, `'mctl-rules'`, `'mctl-support'` and `S_BACKEND`, so the existing loop proves R9 for repos.
  - Covers loop: replace `'minio'` with `'plugin-barman-cloud'` and add `'cert-manager-dns01'`, `'traefik-podscrape'`, `'grafana-iac'`, `'tempo-datasource'` and `'tracing'`.
  - `ignored_components` loop: add `'descheduler'` and `'obi-spike'`.
  - Add one test that `IGNORED_REPOS` contains none of `S_AGENT`, `'mctl-coolify-mcp'`, `'mctl-getmatch'` or `'mctl-glovo'` (R7).
- MCP: add one assertion, in `test/mcp-catalog.test.ts` or wherever `buildCatalog` is already exercised, that the generated catalog text does not match `/minio/i`. Add one in `test/llms-txt.test.ts` that `public/llms.txt` does not either.

### 5. Journal entry
Create `src/content/journal/2026-12-10-q40-drift-cleanup.md`. It must not name a removed slug or a third party, and it must not contain "MinIO" (R2, R10). The copy is fixed, character for character:

```yaml
---
service: portfolio
issue: https://github.com/mctlhq/portfolio/issues/294
proposal_slug: issue-294-q40-drift-cleanup-minio-is-gone-ignore-l
status: in_progress
visibility: public
indexing: noindex
title:
  en: "Q40: drift cleanup: the object store is gone, ignore lists catch up"
  ru: "Q40: уборка дрейфа: объектного хранилища больше нет, списки исключений догоняют"
seoTitle: "Q40: drift cleanup — Dmitrii Mashkov"
decided:
  en: "The in-cluster object store was decommissioned on 2026-10-11, so the stack item now reads CloudNativePG and Valkey, and its evidence names the CloudNativePG backup plugin instead. Eight platform components that appeared since the last cleanup are assigned to the stack items they belong to or explicitly ignored, the drift script ignores three more repositories that are a sandbox or private, and a renamed one is corrected. The weekly drift report now lists only the four repositories that are waiting for their own project cards."
  ru: "Объектное хранилище в кластере выведено из эксплуатации 2026-10-11, поэтому пункт стека теперь звучит как CloudNativePG и Valkey, а в доказательствах вместо него указан плагин резервного копирования CloudNativePG. Восемь компонентов платформы, появившихся с прошлой уборки, отнесены к своим пунктам стека или явно исключены, скрипт дрейфа исключает ещё три репозитория — песочницу и приватные, — а переименованный исправлен. Еженедельный отчёт о дрейфе теперь показывает только четыре репозитория, которые ждут своих карточек проектов."
issue_opened_at: '2026-12-10T20:23:58Z'
interventions: []
---
```

Add `proposal_approved_at` only if it is known at implementation time, in the same quoted UTC form. The closure workflow (`.github/workflows/journal-closure.yml`) fills `pr`, `merged_at`, `release` and `released_at` and flips `status`, as it did for Q39. Leave the body empty unless the schema requires one. Previous entries such as Q39 carry no body.

## Alternatives

1. **Keep MinIO on the page and only add it to `ignored_components`.** Rejected: the page would still claim a component that no longer runs, which is the main defect the issue names.
2. **Ignore `mctl-agent`, `mctl-coolify-mcp`, `mctl-getmatch` and `mctl-glovo` to get a fully empty report now.** Rejected: the owner decided on 2026-12-10 that all four get cards. Ignoring them would hide work that is still owed, and the issue forbids it.
3. **Keep the 2026-10-03 snapshot tests and patch their expectations** (for example, expect `minio` as a candidate). Rejected: a snapshot test is only useful if it describes a real observed state. The 2026-10-03 organisation no longer exists, and mixing an old org with the new evidence and ignore list asserts a state nobody observed. A fresh dated snapshot pins what AC5 asks for.
4. **Add evidence paths for the new components** (for example, `plugin-barman-cloud.yaml`). Rejected as scope creep: the issue specifies covers only, and every new path is one more thing the weekly run can report missing.

## Platform impact

- No migration and no runtime change. Only static content, one data file, one exported constant and tests change. The site ships through the usual release-please, release-deploy path. The MCP Worker picks up the new catalog with the next release through its existing workflow.
- MCP compatibility (ADR-0007): only string values inside `stack` change, not the schema. `test/mcp-compat.test.ts` validates results against recorded output schemas, not text, so older fixtures stay compatible. Recorded fixtures keep "MinIO" as history.
- Risk: the removed-slug guard fails if a test or the journal entry names `mctl-agent`, `mctl-pairdesk` or `pfeifenpatenschaft-backend` literally. Mitigation: use the existing `S_*` part-assembled constants. The journal copy above avoids them.
- Risk: the snapshot drifts from reality again before the next weekly run (a new repo or component). Mitigation: none needed in this cycle. The weekly report would reopen or update #134, which is the designed behaviour.
- Risk: the `infrastructure/...` evidence paths were not observable in this checkout. The 2026-12-06 report lists none of them as missing, so they are taken as present.
