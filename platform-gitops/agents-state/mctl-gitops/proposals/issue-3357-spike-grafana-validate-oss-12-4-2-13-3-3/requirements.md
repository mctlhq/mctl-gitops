# Grafana OSS 12.4.2 -> 13.3.3 upgrade: research evidence, isolated rehearsal design and separate Claude Code Stats plugin PoC plan

## Context

Issue mctlhq/mctl-gitops#3357 (owner GO_RESEARCH, 2026-12-09) asks for a
research-only spike. It must decide whether Grafana on grafana.mctl.ai can move
from OSS 12.4.2 to 13.3.3, and how, without touching production. Today Grafana
runs as the `grafana` subchart of `victoria-metrics-k8s-stack` 0.72.5 in the
`monitoring` Argo CD Application
(`platform-gitops/bootstrap/templates/observability/monitoring.yaml`, blob
3084dc0939fd0fe6ddf1b05989e1a7e9a507ea94 at mctl-gitops
921474a41bfc273a14d6704416102436fde0dc32). Its state is in the `grafana`
database on CNPG `shared-pg`. Sign-in goes through ZITADEL generic OAuth with
strict admin-only role mapping. That Application has automated sync with
`prune` and `selfHeal`, so merging a change deploys it.

The main risk is in Grafana 13.0, not in 13.3.3 itself. Upstream's 13.0 upgrade
guide says 13.0 migrates folders and dashboards into unified storage once, at
startup. After that, a downgrade reads stale legacy tables and the only
supported rollback is to restore the pre-upgrade database. 13.0 also turns off
numeric-id datasource APIs, tightens RBAC, removes `grafana-cli`/`grafana-server`
and the image renderer, and requires React 19 plugins. So reverting the image
does not roll back the database. The issue also asks for an optional plugin
PoC: `timurdigital-claudestats-app`, which needs Grafana 13.2 or later. That
PoC has to stay separate from the upgrade and from the native DevLoop dashboard
(mctlhq/mctl-agents#1101), which must keep shipping on 12.4.2.

## User stories

- AS a platform owner I WANT pinned evidence and a PASS/FAIL/UNKNOWN compatibility matrix for 12.4.2 -> 13.3.3 SO THAT I can authorize or refuse a rehearsal from facts, not assumptions.
- AS a platform operator I WANT a disposable rehearsal design with its own database, credentials, SSO client and no alert delivery SO THAT 13.x migration behaviour is proven without risk to production Grafana or shared-pg.
- AS a platform operator I WANT a backup, restore and rollback runbook that treats the database as the rollback unit SO THAT a failed upgrade can be undone without running the 12.4.2 binary on a migrated schema.
- AS a reviewer I WANT the eventual production change planned as one minimal Grafana-only GitOps PR, with a cutover gate that auto-sync cannot skip, SO THAT no unreviewed merge can start a migration.
- AS the owner of the native DevLoop dashboard (#1101) I WANT the Claude Code Stats plugin evaluated separately and afterwards SO THAT rejecting the plugin never blocks the native dashboard.

## Acceptance criteria (EARS)

- WHEN the research deliverable is produced THE SYSTEM SHALL record the mctl-gitops commit SHA, the `monitoring.yaml` blob SHA, the chart version (`victoria-metrics-k8s-stack` 0.72.5), the Grafana image tag, and the grafana-iac provider pin (`grafana/grafana` 4.47.0, OpenTofu `~> 1.13.0`) that it evaluated.
- WHEN the research deliverable is produced THE SYSTEM SHALL include a compatibility matrix with one row per item: chart, image and digest, plugins and versions, datasources (VictoriaMetrics/Prometheus, Loki, Tempo, Tempo eval, PostgreSQL academy), dashboard panel types, grafana.ini settings, OAuth, grafana-iac, database migration, alerting, RBAC/ACL and backups. Each row SHALL be PASS, FAIL or UNKNOWN and SHALL cite its evidence source.
- IF an item's evidence was not observed (for example live pod state, effective plugin versions, or the bundled Grafana subchart version) THEN THE SYSTEM SHALL mark it UNKNOWN and SHALL NOT report it as PASS.
- WHEN the rehearsal is designed THE SYSTEM SHALL specify a separate namespace, a separate PostgreSQL instance and credentials, a separate test OIDC issuer/client reproducing the production claim, PKCE and logout contract (OAuth-disabled mode is diagnostic only, never an SSO PASS), no Alertmanager or contact-point delivery, and no network path to `shared-pg-rw.platform-db` for writes.
- WHEN the rehearsal is designed THE SYSTEM SHALL compare a 12.4.2 baseline with the candidate on identical configuration. The comparison SHALL cover render/lint, health, schema migration (`unifiedstorage_migration_log`), login/logout, negative unauthorized-access tests, org/folder ACL, dashboard provisioning, query parity for VictoriaMetrics, Loki, Tempo and PostgreSQL, a no-op grafana-iac plan, and resource and latency baselines.
- WHEN the rollback runbook is written THE SYSTEM SHALL name the restore of the pre-upgrade `grafana` database (logical dump or selective recovery of only Grafana from PITR into an isolated restore cluster; never rewind live shared-pg) as the only rollback for a migrated schema. It SHALL state RPO, RTO, the stop-writers step and the rollback checkpoint.
- IF a rollback is needed after the 13.x pod has started against the database THEN THE SYSTEM SHALL require restoring the pre-upgrade database before any 12.4.2 pod starts, and SHALL NOT allow an image-only revert.
- WHILE the upgrade cutover runs THE SYSTEM SHALL ensure that no 12.4.2 pod and 13.x pod share the `grafana` database at the same time. Require a separately reviewed declarative maintenance fence that survives ArgoCD selfHeal and parent reconciliation, stops all Grafana and IaC writers, verifies zero writer sessions, and explicitly controls migration and rollback. Recreate is necessary for non-overlap but is not a backup fence.
- WHEN the production PR is planned THE SYSTEM SHALL limit it to the Grafana image (tag plus digest), the plugin version pins and settings the rehearsal proved necessary. Chart, VictoriaMetrics, Loki and Tempo versions SHALL stay unchanged unless shown strictly required and approved separately.
- WHILE the `monitoring` Application keeps `syncPolicy.automated` with `selfHeal: true` THE SYSTEM SHALL require that the upgrade PR is merged only after an independently verified maintenance fence and recorded backup/restore checkpoint, inside a maintenance window and with explicit human approval. The plan SHALL account for parent reconciliation and demonstrate that neither auto-sync nor other writers can bypass the fence. Merge equals deploy; a draft PR or manual scale-to-zero alone is insufficient.
- WHEN the plugin PoC is planned THE SYSTEM SHALL require a pinned signed version, a license and source review, an outbound-traffic and telemetry review, synthetic OTLP metrics only, and proof that no prompts, completions, credentials or personal data reach Grafana. It SHALL keep the Usage Ledger authoritative.
- THE SYSTEM SHALL end the deliverable with exactly one evidence-derived recommendation: GO_REHEARSAL, AMEND or DEFER. GO_REHEARSAL requires a supported patched candidate, feasible isolated environment, chart render and reviewed safety prerequisites; unresolved blocking evidence requires AMEND or DEFER, never a default GO. Rehearsal execution still requires separate owner approval.
- WHILE this proposal is implemented THE SYSTEM SHALL NOT change any file that Argo CD syncs to production, install any plugin, create credentials or OAuth clients, or run a rehearsal in any cluster.

## Out of scope

- Upgrading production Grafana, running the rehearsal, and running the plugin PoC. Each needs its own reviewed authorization.
- Any chart, VictoriaMetrics, Loki or Tempo upgrade.
- Changes to tenant access, ZITADEL clients, NetworkPolicies, `role_attribute_path`, or #1601 (left open and unchanged).
- Grafana Cloud, paid services, a new telemetry backend, or new always-on services. ADR-0001 (Tempo-only traces) stays as it is.
- The native DevLoop dashboard (mctlhq/mctl-agents#1101) and mctl-claude-remote#195.

## Open questions

- Live state is partly observable through ArgoCD. On 2026-12-12 at the review check, monitoring was Healthy/Synced, chart 0.72.5, GitOps revision `6b233fb9626f890dcedf77e3a63d6f34c9494359`; Healthy pod `monitoring-grafana-689cbc77d4-4vn8b` declared image `grafana/grafana:12.4.2`. Record source and timestamp; effective image digest, installed plugin version, UI state and backup/WAL health remain UNKNOWN.
- Which Grafana subchart version `victoria-metrics-k8s-stack` 0.72.5 bundles, and whether it supports 13.x (`helm` was not available in this run). This is UNKNOWN.
- Rehearsal data: a sanitized synthetic fixture (default in this proposal) or an explicitly authorized, protected restore of the `grafana` database?
- Rehearsal location: the preprod k3s-preview cluster (`infrastructure/k3s-preview/`), a separate namespace on the production cluster, or local kind/k3d? The default is local or preprod, never the production namespace `monitoring`.
- shared-pg backups use gzip with R2 server-side storage. No client-side encryption is configured in `infra-components/data/cnpg/shared/object-store.yaml`. Does R2 at-rest encryption meet the issue's "encrypted" requirement, or must the logical dump also be encrypted (for example with age)?
- Security advisories for 13.3.3 versus 13.4.0 and the upstream support window were not verified. The default candidate stays 13.3.3, the latest patch of an established minor, pending that check.
- The `monitoring` Application is in Argo CD project `default`. The `mctl_propose_release_window` tool says it never touches `default`, so a deny sync window is not available as the gate. A PR hold is not a sufficient fence. Design and rehearse a separately reviewed declarative maintenance procedure that survives both child and parent reconciliation; if no enforceable mechanism is demonstrated, block production GO.
