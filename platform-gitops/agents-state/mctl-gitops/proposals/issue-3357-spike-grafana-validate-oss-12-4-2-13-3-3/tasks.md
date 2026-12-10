# Tasks: issue-3357-spike-grafana-validate-oss-12-4-2-13-3-3

All tasks are documentation-only. No file under `platform-gitops/`,
`infrastructure/` or `.github/` changes. No rehearsal, plugin install,
credential, OAuth client or cluster mutation is performed.

- [ ] 1. Create `docs/spikes/3357-grafana-13-upgrade.md` with a **Pinned evidence** section — DoD:
  - The section records mctl-gitops commit `921474a4...`, `monitoring.yaml` blob `3084dc09...`, chart `victoria-metrics-k8s-stack` 0.72.5, Grafana `12.4.2` (tag only), grafana-iac provider `grafana/grafana` 4.47.0 / OpenTofu `~> 1.13.0`, and shared-pg `postgresql:17.11@sha256:7066...`.
  - Upstream doc URLs carry their fetch date.
  - It includes an empty operator-filled "Live state" table with who and when columns: running image digest, `grafana cli plugins ls`, Argo CD sync/health, last `Backup` CR phase, and counts of UI-made dashboards, folders, alert rules and service accounts.
  - Every unobserved value is written as UNKNOWN.
- [ ] 2. Add the compatibility matrix to the same doc (depends on 1) — DoD:
  - It has every row from design.md's matrix, and each row has PASS/FAIL/UNKNOWN and a cited file:line or upstream URL.
  - It explicitly covers chart subchart, image digest, VM plugin version and React 19, `GF_INSTALL_PLUGINS` on 13.x, panel types, datasources, unified-storage migration, legacy datasource-id API, grafana-iac, OAuth strict role mapping, `sqlExpressions`/CVE-2026-27876, renderer, Alertmanager API, RBAC, rolling-update overlap, and backups/encryption.
  - No row is PASS without evidence.
- [ ] 3. Add the security/support review to the same doc (depends on 1) — DoD:
  - It lists published Grafana security advisories affecting 12.4.2, 13.3.3 and 13.4.0, with links.
  - It states the 13.x support window.
  - It confirms or amends the candidate (13.3.3 by default) with a written reason.
- [ ] 4. Create `docs/spikes/3357-grafana-13-rehearsal.md` (depends on 2) — DoD:
  - It specifies an isolated namespace or cluster, never `monitoring` or shared-pg.
  - It specifies a disposable PostgreSQL 17.11 with throwaway credentials.
  - Fixture default is sanitized and synthetic. A protected restore is used only under separate authorization, via `docs/runbooks/restore.md`.
  - There is no ZITADEL client mutation and no alert delivery.
  - It contains the 12-step baseline-vs-candidate procedure from design.md, with exact commands and pass criteria: health, migration log, ACL, provisioning, per-panel query hash parity for VictoriaMetrics/Loki/Tempo/PostgreSQL, grafana-iac `tofu plan` no-op only, login/logout and negative tests, resource/p95 baseline, and restore-then-12.4.2 rollback drill.
  - It states that executing it needs a separate authorization.
- [ ] 5. Create `docs/runbooks/grafana-13-upgrade.md` (depends on 4) — DoD:
  - It contains the backup checkpoint (on-demand CNPG plugin `Backup` plus age-encrypted `pg_dump -Fc -d grafana` in versioned R2 key, with a restore test on a disposable DB).
  - It states RPO 0 for stopped writers and PITR as the fallback, and the RTO target.
  - It contains the cutover order: scale to 0, checkpoint, enqueue, sync, smoke checklist.
  - It contains the rollback order: scale to 0, restore DB, revert PR, start.
  - It contains a bold rule that an image-only revert onto a migrated DB is forbidden.
  - It states that VMRule/VMAlertmanager alerting is unaffected.
- [ ] 6. Add the production PR plan to the runbook (depends on 5) — DoD:
  - The plan touches only the `grafana:` block of `bootstrap/templates/observability/monitoring.yaml`: image `13.3.3` with digest, VM plugin pinned in both `env.GF_INSTALL_PLUGINS` and `plugins` (or the mechanism the rehearsal proves), `deploymentStrategy.type: Recreate` (optionally as its own earlier PR), and only toggles the rehearsal proved.
  - The chart, VM, Loki and Tempo versions are unchanged.
  - It documents the auto-sync gate: draft until the checkpoint is recorded on the PR, enqueue by the owner only inside the window. It notes that project `default` excludes sync-window tooling.
  - The smoke checklist is listed.
- [ ] 7. Create `docs/spikes/3357-claudestats-plugin-poc.md` (depends on 2) — DoD:
  - The PoC is gated on the rehearsal's PASS.
  - It covers: pinned signed version, license, source and dependency review, outbound-traffic test with egress denied, synthetic OTLP via the existing collector pattern into a rehearsal VMSingle, actual Claude Agent SDK and CLI series coverage, and a cardinality limit.
  - Logs/events and enhanced telemetry are explicitly off, so the Prompts tab is out.
  - It states: no Grafana Cloud, Usage Ledger authoritative, no install in the upgrade PR, #1101 independent.
- [ ] 8. Finish `docs/spikes/3357-grafana-13-upgrade.md` with the recommendation (depends on 2-7) — DoD:
  - The doc ends with exactly one of GO_REHEARSAL | AMEND | DEFER (default GO_REHEARSAL, rehearsal scope only), the prerequisites, and the list of separate authorizations still needed (rehearsal, production upgrade, plugin PoC).
  - It links the four docs.
  - It links issues #1601, #3004, #3171, #3282, mctlhq/.github#462 and mctlhq/mctl-agents#1101, and states that none of them is changed.

## Tests

- [ ] T1. `git diff --name-only origin/main` lists only files under `docs/`.
- [ ] T2. `validate-manifests.yml` passes unchanged. This is expected, since no manifest is touched.
- [ ] T3. Each matrix row has a verdict in {PASS, FAIL, UNKNOWN} and a non-empty evidence cell. Check with `grep` / a table lint in review.
- [ ] T4. Every file:line citation in the docs resolves at the pinned commit. The reviewer spot-checks `monitoring.yaml` lines 387-583 and 1454-1485, `grafana-iac/iac/versions.tf`, and `cnpg/shared/scheduled-backup.yaml` / `object-store.yaml`.
- [ ] T5. The runbook text contains no secret values or Vault tokens, and the rehearsal uses no production Vault paths or ZITADEL client ids.

## Rollback

The change is documentation only. Revert the docs PR. No cluster, database,
credential or Argo CD state is affected. The production rollback for the later
upgrade itself is the runbook's database restore procedure (task 5), not an
image revert.
