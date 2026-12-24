# Q40: drift cleanup -- MinIO is gone, ignore lists catch up

## Context

The weekly drift report (mctlhq/portfolio#134, generated 2026-12-06) shows four kinds of drift between the site and the live organisation. (1) Eight repositories have no `/work/` card. (2) A stack evidence file is missing: `platform-gitops/bootstrap/templates/data/minio.yaml`. (3) Eight bootstrap components are on no stack item and on no ignore list. (4) `IGNORED_REPOS` still names `mctl-rule`, a repository that was renamed to `mctl-rules`. The in-cluster MinIO was decommissioned on 2026-10-11. The home page and the approach page still list "CloudNativePG, Valkey and MinIO" under "What I run" / "Proven open source", and the MCP `stack` answer, built from the same strings, repeats it. The site states something that is not true, and correcting that is the main point of this cycle.

This cycle fixes everything in the report except the four repositories the owner decided on 2026-12-10 will get `/work/` cards in later cycles (`mctl-agent`, `mctl-coolify-mcp`, `mctl-getmatch`, `mctl-glovo`). Afterwards the drift report run against the live organisation lists exactly those four repositories and has nothing in any other section.

## User stories

- AS a visitor reading "What I run" I WANT the list to name only what actually runs SO THAT I can trust the rest of the page.
- AS an AI client calling the portfolio MCP server I WANT the stack answer to match the platform SO THAT I do not repeat a decommissioned component.
- AS the site owner I WANT the weekly drift report to show only real, open work SO THAT an empty report actually means "no drift" and #134 closes itself.

## Acceptance criteria (EARS)

R1. WHEN the site is built THE SYSTEM SHALL render the fourth "What I run" / "Proven open source" item as `CloudNativePG and Valkey` in English and `CloudNativePG и Valkey` in Russian. This holds in `RUN_ITEMS_EN` / `RUN_ITEMS_RU` in `src/i18n/ui.ts` and therefore in `ui.detailsRunItems` and `ui.detailsStackItems`. Index 3, the item count (9 and 13) and the order stay unchanged.

R2. WHILE the site is built from this tree THE SYSTEM SHALL NOT contain the string `MinIO` (case-insensitive) in any of these: a `ui` string in `src/i18n/ui.ts`, `src/data/stack-evidence.json`, `public/llms.txt`, the generated MCP catalog (`buildCatalog` output in `scripts/build-mcp-catalog.mjs`), or this cycle's journal entry. Journal entries and ADRs dated before this cycle, and the recorded MCP fixtures under `test/fixtures/mcp-*/`, are history and stay byte-for-byte as written.

R3. WHEN `src/data/stack-evidence.json` is read THE SYSTEM SHALL have, for the item `CloudNativePG and Valkey`:
   - evidence: exactly `platform-gitops/bootstrap/templates/data/cloudnative-pg.yaml`, `platform-gitops/infra-components/data/cnpg` and `platform-gitops/bootstrap/templates/data/valkey.yaml` (all `repo: mctl-gitops`, in that order). The `minio.yaml` path is removed.
   - covers: exactly `["cloudnative-pg", "cnpg-rbac", "shared-pg", "valkey", "plugin-barman-cloud"]`. `minio` is removed.

R4. WHEN `src/data/stack-evidence.json` is read THE SYSTEM SHALL assign components exactly as follows (new entries appended after the existing ones, existing entries unchanged):
   - "Traefik and cert-manager" covers: `["traefik-origin-cert", "traefik-origin-pull", "cert-manager-dns01", "traefik-podscrape"]`
   - "VictoriaMetrics, Grafana, Loki and OpenTelemetry" covers: `["monitoring", "monitoring-externalsecret", "loki", "loki-datasource", "promtail-podscrape", "otel-collector", "grafana-iac", "tempo-datasource", "tracing"]`
   - `ignored_components`: `["image-prune", "local-path-provisioner", "academy-postgres-datasource", "eval-candidates", "eval-namespace", "forgejo", "zitadel", "reflector", "descheduler", "obi-spike"]`

R5. WHILE `stack-evidence.json` is read THE SYSTEM SHALL keep every other item's `item`, `evidence` and `covers` unchanged. No item is added or removed (13 items, in the same order as `ui.detailsStackItems.en`).

R6. WHEN `IGNORED_REPOS` in `scripts/org-drift.mjs` is read THE SYSTEM SHALL equal, in this order:
   `'.github', 'portfolio', 'mctl-rules', 'mctl-web', 'mctl-docs', 'mctl-claude-remote', 'mctl-alice', 'projects-mcp', 'newton-mcp-gateway', 'mctl-pairdesk', 'bridge-step0-sandbox', 'mctl-support', 'pfeifenpatenschaft-backend'`.
   `mctl-rule` is corrected in place to `mctl-rules`. Each of the four entries this cycle touches carries a trailing comment:
   - `bridge-step0-sandbox`: `// throwaway sandbox, no real code`
   - `mctl-rules`: `// private, internal rules`
   - `mctl-support`: `// private`
   - `pfeifenpatenschaft-backend`: `// private client work`

R7. IF any of `mctl-agent`, `mctl-coolify-mcp`, `mctl-getmatch`, `mctl-glovo` is evaluated by `computeDrift` THEN THE SYSTEM SHALL report it as uncarded. None of the four is added to `IGNORED_REPOS`.

R8. WHEN `computeDrift` runs over the 2026-12-10 snapshot (the live organisation repository list and the live mctl-gitops bootstrap listing recorded in `test/org-drift.test.ts`, with the real cards and the real `stack-evidence.json`, all evidence present) THE SYSTEM SHALL return:
   - `uncardedRepos`: exactly `mctl-agent`, `mctl-coolify-mcp`, `mctl-getmatch` and `mctl-glovo`, all public and non-fork, in that order
   - every other section empty: `staleCards`, `missingEvidence`, `candidateComponents` and `unknown`

R9. WHEN any of `plugin-barman-cloud`, `cert-manager-dns01`, `traefik-podscrape`, `grafana-iac`, `tempo-datasource` or `tracing` is removed from the covers THE SYSTEM SHALL report it as a candidate component over that snapshot. The same holds when `descheduler` or `obi-spike` is removed from `ignored_components`. WHEN any of `bridge-step0-sandbox`, `mctl-rules`, `mctl-support` or `pfeifenpatenschaft-backend` is removed from `IGNORED_REPOS` THE SYSTEM SHALL report it as uncarded.

R10. WHILE files under `src/` and `test/` are scanned by the removed-slug guard in `test/projects.test.ts` THE SYSTEM SHALL contain no word-bounded literal of a removed slug (`mctl-agent`, `mctl-pairdesk`, `pfeifenpatenschaft-backend`, ...). Tests assemble these names from parts, as `S_AGENT` / `S_BACKEND` / `S_PAIRDESK` already do, and the journal entry does not name them.

R11. WHEN the cycle is implemented THE SYSTEM SHALL contain a public journal entry `src/content/journal/2026-12-10-q40-drift-cleanup.md` that uses the exact copy in design.md section "Journal entry".

R12. WHEN `npm test` and `npm run build` run THE SYSTEM SHALL pass both. No dependency is added, and no file under `.github/` changes.

## Out of scope

- The four `/work/` cards (`mctl-agent`, `mctl-coolify-mcp`, `mctl-getmatch`, `mctl-glovo`).
- Any change to how the drift report is computed or scheduled (`computeDrift`, `listOrgRepos`, `listBootstrapFiles`, `syncDriftIssue`, `.github/workflows/weekly-refresh.yml`).
- Closing mctlhq/portfolio#134 by hand. The weekly run closes it when there is no drift.
- Rewording any other stack item, or adding an item. Tempo and the descheduler are not named on the page in this cycle.
- Editing older journal entries, ADRs or recorded `test/fixtures/mcp-*` files that mention MinIO.
- Any new dependency and any file under `.github/`.

## Open questions

- The issue supplies no copy for this cycle's journal entry. The proposal fixes it in design.md. The issue title contains "MinIO". Under R2 no page may mention MinIO after this cycle, and this entry renders as a page, so the entry title says "the object store" instead. The reviewer should confirm the copy, or replace it before approval.
- AC5 of the issue ("run against the live organisation after the change") is a live network run that needs `GH_TOKEN` / `GH_WRITE_TOKEN`. The implementer meets it with the 2026-12-10 snapshot test (R8), recorded from the live organisation and the mctl-gitops checkout today. The actual live run after merge is a reviewer step: it is the next weekly-refresh run, or a manual dispatch of it.
