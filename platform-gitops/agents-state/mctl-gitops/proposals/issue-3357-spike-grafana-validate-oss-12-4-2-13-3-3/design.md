# Design: issue-3357-spike-grafana-validate-oss-12-4-2-13-3-3

## Current state

Pinned revision: mctl-gitops `921474a41bfc273a14d6704416102436fde0dc32`. In that
revision, `platform-gitops/bootstrap/templates/observability/monitoring.yaml` is
blob `3084dc0939fd0fe6ddf1b05989e1a7e9a507ea94`, the blob the issue cites.

### Grafana deployment (`monitoring.yaml`)
- Argo CD Application `monitoring`, project `default`, multi-source. The chart
  is `victoria-metrics-k8s-stack` `targetRevision: "0.72.5"` (lines 11-13),
  and Grafana is its `grafana:` subchart (lines 387-583).
- Image: `image.tag: "12.4.2"`, tag only and not digest-pinned. The comment on
  line 389 records it as the CVE-2026-27876 fix release.
- `grafana.ini.feature_toggles.sqlExpressions: "false"` (CVE-2026-27876
  mitigation, line 518). There are no other feature toggles, so the Git Sync
  flags (`provisioning`, `kubernetesDashboards`, ...) are not set explicitly.
- Database: `type: postgres`, `host: shared-pg-rw.platform-db.svc.cluster.local:5432`,
  `name: grafana`, `ssl_mode: require`, `max_open_conn: 4`, `max_idle_conn: 2`
  (lines 454-460). Credentials come from `envValueFrom` `GF_DATABASE_USER` /
  `GF_DATABASE_PASSWORD` <- Secret `grafana-db-creds`, which the ESO
  ExternalSecret in `infra-components/data/cnpg/shared/secrets.yaml` (~line 880)
  syncs from Vault `platform/grafana/database`.
  The comment says a rolling update runs the old and new pod side by side
  (lines 447-451). That is fine on 12.x but dangerous across a schema migration.
- Auth: `disable_login_form: true`, `oauth_auto_login: true`, the
  `__Host-grafana_session` cookie, and `auth.basic.enabled: true` for the
  grafana-iac Job only. `auth.generic_oauth` points at ZITADEL `auth.mctl.ai`
  with PKCE and
  `role_attribute_path: "contains(groups[*], 'admins') && 'GrafanaAdmin' || ''"`,
  `role_attribute_strict: true`, `allow_assign_grafana_admin: true`
  (lines 480-515). The client id, secret and sign-out URL come from Secret
  `grafana-oidc-zitadel`, which the zitadel-iac Job writes and which is in
  ignoreDifferences.
- Hardening: `snapshots.external_enabled: false`, `public_dashboards.enabled: false`,
  `cookie_secure: true`, `disable_brute_force_login_protection: false`.
- Plugins: `env.GF_INSTALL_PLUGINS: victoriametrics-metrics-datasource` and
  `plugins: [victoriametrics-metrics-datasource]` (lines 537-538, 573-574).
  **No version is pinned**, so every pod start installs the latest catalogue
  version from grafana.com. Neither the effective version nor its React 19
  readiness is recorded anywhere in git.
- Sidecars: dashboards (label `grafana_dashboard=1`, `searchNamespace: ALL`,
  `folderAnnotation: grafana_folder`, `foldersFromFilesStructure: true`) and
  datasources are enabled. `defaultDashboardsEnabled: true` adds the chart's
  own dashboards.
- No `persistence` block, no `deploymentStrategy`, no renderer configuration.
- `syncPolicy.automated: {prune: true, selfHeal: true}`, `ApplyOutOfSyncOnly`,
  `ServerSideApply`, `ServerSideDiff=false`, retry limit 5 (lines 1454-1485).
  Merging to `main` deploys.

### Around Grafana
- Edge and network: `infra-components/observability/grafana-access/middleware.yaml`
  strips `Authorization` at Traefik. `networkpolicy.yaml` (`grafana-ingress`)
  admits only traefik, `grafana-iac` and `vmagent` on TCP 3000, and only for
  ingress. Egress is unrestricted, which is what lets `GF_INSTALL_PLUGINS`
  reach grafana.com.
- Datasources (sidecar ConfigMaps under `bootstrap/templates/observability/`):
  `loki-datasource.yaml` (Loki, uid `P8E80F9AEF21F6940`, loki-stack:3100),
  `tempo-datasource.yaml` (Tempo uid `tempo` -> `tempo.tracing:3200`, and
  Tempo (eval) uid `tempo-eval`), `academy-postgres-datasource.yaml` (postgres,
  uid `mctl-academy-readonly-pg`, `$__env{ACADEMY_RO_DB_PASSWORD}`), and the
  chart's own VictoriaMetrics/Prometheus datasource.
- Dashboards: 11 ConfigMaps in `infra-components/observability/grafana-dashboards/`.
  Their panel types are all core: timeseries 93, stat 84, row 48, text 25,
  bargauge 9, gauge 8, table 5, logs 4, barchart 3, heatmap 1. No Angular or
  third-party panel types appear. Datasource refs are 457 `prometheus`,
  18 `loki` and 7 `postgres`, with no ref to the `victoriametrics-metrics-datasource`
  type, so the repo's dashboards may not depend on the VM plugin at all.
- grafana-iac (`bootstrap/templates/observability/grafana-iac.yaml`,
  `helm-charts/grafana-iac/`): an OpenTofu Job (PostSync plus hourly CronJob).
  It pins provider `grafana/grafana` `4.47.0` (`iac/versions.tf`,
  `.terraform.lock.hcl`), manages only `grafana_folder_permission.internal`
  (`iac/folders.tf`), and enforces `allowedActions: "no-op read create update"`
  with `allowedDeletes: ""` (`values.yaml`). Its image is digest-pinned, and
  `validate-manifests.yml` (job `grafana-iac`) fails a render without
  `image.digest`. Runbook: `docs/runbooks/grafana-iac.md`.
- Database and backups: CNPG `shared-pg`, `instances: 2`, image
  `postgresql:17.11@sha256:7066...` (`infra-components/data/cnpg/shared/cluster.yaml`).
  The role `grafana` has `connectionLimit: 10`, and the comment says
  "migrations run on one connection". Database `grafana` is in `databases.yaml`
  (~line 285). Backups go through the Barman Cloud Plugin to R2
  `s3://vault-backup/postgres-backups/shared-pg`: WAL archive plus daily base
  backup at 02:00 UTC (`scheduled-backup.yaml`), gzip, `retentionPolicy: "14d"`
  (`object-store.yaml`), and no client-side encryption field. The restore drill
  into a separate namespace `pg-restore-drill` / cluster `shared-pg-drill` is
  documented in `docs/runbooks/restore.md`.
- Traces: ADR-0001 (`docs/adr/0001-agent-execution-trace-backend.md`) is
  Tempo-only. This proposal leaves it unchanged.

### Upstream facts (fetched 2026-12-09 from grafana.com docs)
- 13.0 (`upgrade-v13.0`):
  - Folders and dashboards migrate once to unified storage at startup
    (`unifiedstorage_migration_log`). After a downgrade Grafana reads stale
    legacy tables, so rollback = restore the pre-upgrade DB backup.
  - 13.0.0 was pulled for a Git Sync data-loss bug, fixed in 13.0.1.
  - Datasource numeric-`id` APIs are off by default (`datasourceLegacyIdApi`
    re-enables them).
  - The image renderer plugin, `grafana-cli` and `grafana-server` are removed.
  - Some Grafana Alertmanager endpoints are removed or made admin-only.
  - RBAC is tightened for global datasource-uid roles and annotation roles.
  - `renderAuthJWT` is on by default.
  - Plugins must be React 19-ready: upgrade plugins before and after the
    Grafana upgrade.
- 13.1, 13.2 and 13.3 guides: no technical notes. Each says to run
  `grafana cli plugins update-all` afterwards and to back up the DB first.
- `timurdigital-claudestats-app` docs: minimum Grafana 13.2.0. It needs a
  Prometheus-compatible source and uses Loki for the Prompts, Workflow,
  Reliability and Security tabs. Data reaches it through OTLP, either Grafana
  Cloud or a self-hosted OTel Collector. Version, signature level, license and
  publisher are not stated on the page.

Deployed state checked:
- `mctl_list_services(team=admins)`: complete=true, 8 catalogue services. The
  `monitoring` Application and Grafana are **not** listed, because they are a
  platform Application in project `default`, not a tenant service. Live Grafana
  image/digest, effective plugin version, Synced/Healthy status and pod
  resources were therefore **not observed** in this run. They are recorded as
  UNKNOWN, not as absent.
- `$MCTL_GITOPS_ROOT` (`/workdir/mctl-gitops/platform-gitops`): Grafana is not
  a tenant service under `services/`, so nothing deployed-state-specific was
  found there. The clone's `bootstrap/templates/observability/monitoring.yaml`
  is the desired state.
- `helm pull victoria-metrics-k8s-stack 0.72.5`: failed because `helm` is not
  installed in this run. The bundled Grafana subchart version is UNKNOWN.
- Last successful shared-pg backup and WAL archive health: not observed
  (no read tool for CNPG status). UNKNOWN.

## Proposed solution

The implementer adds **documentation only**, in paths Argo CD does not sync.
No file under `platform-gitops/` changes.

1. `docs/spikes/3357-grafana-13-upgrade.md`: the research deliverable.
   - **Pinned evidence**: the SHAs above, plus an operator-filled block with
     live values (running image digest, `grafana cli plugins ls` output,
     `SELECT version()` on shared-pg, the `migration_log` row count, the last
     `Backup` CR status, and counts of UI-managed dashboards, folders, alert
     rules and service accounts via `/api/search` and the alerting provisioning
     API). Each live value records who read it and when.
   - **Compatibility matrix** (initial verdicts from this investigation; the
     rehearsal refines them):

     | Item | Verdict | Evidence / reason |
     |---|---|---|
     | Chart 0.72.5 grafana subchart runs 13.3.3 image | UNKNOWN | subchart version not inspected; must `helm template` and diff |
     | Image pin | FAIL | tag only; plan pins `tag@sha256` (multi-arch index digest, amd64 verified) |
     | VM datasource plugin version / React 19 | UNKNOWN | unpinned, installed at start from grafana.com |
     | `GF_INSTALL_PLUGINS` / chart `plugins` path on 13.x (`grafana-cli` removed) | UNKNOWN | chart init path must be checked in render and rehearsal |
     | Repo dashboards panel types | PASS (repo scope) | core panels only; no Angular |
     | Chart default and UI-made dashboards | UNKNOWN | live inventory required |
     | Datasources Loki/Tempo/Postgres/Prometheus | UNKNOWN | core types; query parity to be shown in rehearsal |
     | Unified-storage migration on Postgres | FAIL for image-only rollback | one-way; restore is the only rollback |
     | Git Sync data-loss bug | PASS | 13.3.3 includes the 13.0.1 fix; Git Sync not enabled in config |
     | Legacy datasource-id API | UNKNOWN | grafana-iac uses only folder permissions; verify plan no-op |
     | grafana-iac provider 4.47.0 against 13.x | UNKNOWN | plan must be no-op in rehearsal |
     | Generic OAuth / strict role mapping | UNKNOWN | no documented change; prove login, logout and negative tests |
     | `sqlExpressions` toggle still valid / CVE still applicable | UNKNOWN | check 13.x advisories |
     | Image renderer removal | PASS | no renderer configured |
     | Grafana Alertmanager API changes | UNKNOWN | platform alerting is VMAlert/VMAlertmanager; UI alert rules unknown |
     | RBAC tightening (annotations, global ds roles) | UNKNOWN | OSS basic roles plus folder ACL; verify |
     | Rolling update during migration | FAIL | default strategy overlaps the pods; needs Recreate or scale-to-zero |
     | Backup: daily base + WAL PITR, 14d | PASS | `scheduled-backup.yaml`, `object-store.yaml` |
     | Backup: client-side encryption | UNKNOWN | not configured; R2 at-rest only |
     | Last successful backup | UNKNOWN | not observed |

   - **Recommendation**: `GO_REHEARSAL`. This authorizes only the isolated
     rehearsal below. Production stays gated on the rehearsal's PASS plus a
     separate review. Candidate: **13.3.3**, not 13.4.0. 13.4.0 is a fresh
     `.0` minor, and 13.3.3 is the latest patch of an established minor that
     satisfies the plugin's `>=13.2`. If the advisory review finds an open
     high or critical CVE in 13.3.3, the doc switches the candidate to the
     next patched release and records why. That is a reviewed AMEND, never a
     silent switch.

2. `docs/spikes/3357-grafana-13-rehearsal.md`: the rehearsal design. It is not
   executed.
   - Environment: local k3d/kind or the k3s-preview cluster, namespace
     `grafana-rehearsal`. Never `monitoring`, never shared-pg.
   - A disposable PostgreSQL 17.11 using the same image digest as shared-pg,
     with fresh throwaway credentials from a local Secret. These are not Vault
     paths in production.
   - Data: a sanitized synthetic fixture by default: 2 orgs, folders with the
     `Internal` ACL shape from `grafana-iac/iac/folders.tf`, the 11 repo
     dashboards, a service account, and one UI-made dashboard and alert rule.
     A protected restore of the real `grafana` DB happens only with explicit
     separate authorization, through the `docs/runbooks/restore.md` drill path
     (`shared-pg-drill`) and `pg_dump -d grafana` from the drill cluster.
   - Identity: `auth.generic_oauth` is disabled, or pointed at a separate
     throwaway OIDC issuer (for example dex in the namespace). The ZITADEL
     `Grafana` project or client is not touched. Admin uses basic auth on a
     port-forward.
   - No alert delivery: no contact points, `unified_alerting` notifications to
     a null receiver, no Alertmanager or Telegram secrets.
   - Datasources: VM, Loki and Tempo parity uses either read-only port-forwards
     into the preprod stack or local fixtures with seeded series. No path to
     production VMSingle, which `vmsingle-access` NetworkPolicy would refuse
     anyway.
   - Procedure:
     1. Render both versions with the same values via `helm template` and
        `kubeconform`.
     2. Start 12.4.2 and load the fixture.
     3. Record the baseline: `/api/health`, dashboard and folder counts with
        UIDs, ACLs, a query-result hash per panel, pod CPU and memory, p95
        latency of `/api/ds/query`.
     4. `pg_dump` the baseline.
     5. Scale to 0 and set the image to 13.3.3.
     6. Start the new pod and capture the migration logs and
        `unifiedstorage_migration_log`.
     7. Repeat step 3 and diff.
     8. Run the grafana-iac `tofu plan` against the instance. It must contain
        only `no-op` / `read`.
     9. Test login and logout, plus negative tests: a user without the
        `admins` group is refused, unauthenticated API calls are refused, and
        a basic-auth login form is not offered.
     10. Rollback drill: restore the dump into a fresh DB, start 12.4.2, and
         rerun step 3. It must equal the baseline.
     11. Negative rollback drill: show and record what 12.4.2 on the migrated
         DB does, to document why it is forbidden.
     12. Tear down.

3. `docs/runbooks/grafana-13-upgrade.md`: the production runbook for the later
   authorized change.
   - Backup checkpoint:
     - an on-demand CNPG `Backup` of shared-pg (plugin method), plus a
       logical `pg_dump -Fc -d grafana`
     - the dump encrypted with age to a key the owner holds, stored in R2
       under a versioned key
     - a restore test of that dump on a disposable DB before cutover
   - RPO: 0 for Grafana state, because writers are stopped before the dump.
     PITR from the WAL archive is the fallback.
   - RTO target: 30 minutes. Restore the dump into a new database
     `grafana_restore`, then a reviewed PR switches `grafana.ini.database.name`,
     or drop/recreate per runbook.
   - Cutover order:
     1. Announce the window.
     2. Scale Grafana to 0, stopping writers. Alerts keep flowing because
        evaluation is VMAlert/VMAlertmanager, not Grafana. Dashboard
        visibility is lost only for the window.
     3. Take the backup checkpoint and verify it.
     4. Enqueue the upgrade PR.
     5. Argo CD syncs.
     6. Watch the migration logs.
     7. Run the smoke checklist: SSO login, the strict-role refusal,
        dashboards present in the correct folders, the Internal folder ACL,
        one query per datasource, grafana-iac Job succeeded with a no-op plan.
     8. Exit the window.
   - Rollback:
     1. Scale to 0.
     2. Restore the pre-upgrade DB.
     3. Merge a revert PR restoring 12.4.2.
     4. Start Grafana.

     Never revert the image alone onto a migrated DB.

4. **Production PR plan**, part of the runbook and not opened now. One PR that
   touches only the `grafana:` block of `monitoring.yaml`:
   - `image.tag: "13.3.3@sha256:<index digest>"`, or `image.sha` if the
     subchart supports it, whichever the render proves.
   - The VM plugin pinned as `victoriametrics-metrics-datasource <version>`, in
     both `env.GF_INSTALL_PLUGINS` and `plugins`. If the rehearsal shows that
     13.x no longer honours `GF_INSTALL_PLUGINS`, the PR moves to the
     mechanism it proves (for example `GF_PLUGINS_PREINSTALL_SYNC`).
   - `deploymentStrategy: {type: Recreate}`, to remove the overlap described
     in lines 447-451.
   - Any toggle the rehearsal proves necessary.

   The PR does **not** change the chart version, VM, Loki or Tempo. Auto-sync
   gate: the `monitoring` Application is in project `default`, which the sync
   window tooling excludes. So the PR stays draft with a "do not enqueue
   before checkpoint" note until the backup checkpoint is recorded on it. It
   is enqueued only by the owner inside the window, after independent review.
   The optional alternative is a separately reviewed PR that temporarily
   removes `syncPolicy.automated` from `monitoring`. It is listed under
   Alternatives, not chosen. The Recreate strategy change can land first as
   its own no-op-on-12.4.2 PR to shrink the upgrade diff.

5. `docs/spikes/3357-claudestats-plugin-poc.md`: the separate PoC plan, used
   only after the 13.x compatibility proof.
   - Pin the plugin version and check its signature level and license.
   - Review the source and dependencies, and any grafana.com phone-home.
   - Check its own outbound requests: run with egress denied and
     `analytics.reporting_enabled=false` / `check_for_plugin_updates=false` in
     the PoC instance only.
   - Feed synthetic OTLP metrics through the existing collector pattern
     (`bootstrap/templates/observability/otel-collector.yaml`) into a
     rehearsal VMSingle. No Grafana Cloud.
   - Verify which `claude_code_*` series the Claude Agent SDK and CLI really
     emit, and measure cardinality.
   - Explicitly **do not enable** `OTEL_LOGS_EXPORTER` or the enhanced
     telemetry beta. The plugin's Prompts tab reads Loki event logs, which
     could carry prompt content, so that tab is a FAIL by policy.
   - The Usage Ledger stays authoritative. There is no auto-install in the
     upgrade PR, and #1101 proceeds whatever the PoC outcome.

## Alternatives

- **Upgrade the whole `victoria-metrics-k8s-stack` chart to a release that
  ships Grafana 13.** Dropped: it couples VMSingle, the operator, vmagent and
  alerting changes to a one-way Grafana DB migration, which the issue forbids
  unless strictly required. It stays a fallback only if the render proves the
  0.72.5 subchart cannot run 13.x, and then it needs separate approval.
- **Image-only bump with rollback by reverting the tag.** Dropped: upstream
  documents that 13.0's unified-storage migration makes a 12.x binary read
  stale legacy tables, and the default rolling update would run both versions
  on one DB.
- **Stage through 13.0.x -> 13.1.x -> 13.2.x.** Dropped as the default.
  Upstream guidance is to upgrade to the latest patch, and 13.1-13.3 list no
  technical notes. The rehearsal records whether the direct 12.4.2 -> 13.3.3
  migration completes. A stepwise path is added only if it fails.
- **Temporarily disable auto-sync on `monitoring` for the cutover.** Not
  chosen: it widens the change to Application spec and needs a restore PR.
  The draft-hold plus scale-to-zero gate gives the same protection with fewer
  moving parts. It stays available if the owner prefers it.

## Platform impact

- This proposal: documentation only. No Argo CD-synced change, no credentials,
  no cluster mutation, no cost.
- Later production upgrade:
  - The schema migration is one-way and handled by restoring the dump.
  - There is a Grafana outage for the window. Alerting is unaffected because
    evaluation and delivery are VMAlert/VMAlertmanager.
  - The Recreate strategy removes zero-downtime rollouts for Grafana. That is
    acceptable for an admin-only tool.
  - Pinning the plugin removes an unreviewed startup download and dependence
    on grafana.com.
- Risks and mitigations:
  - Unknown subchart compatibility -> render diff in the rehearsal.
  - Plugin React 19 breakage -> pin a version proven in the rehearsal.
    Repo dashboards do not reference the plugin type, so falling back to the
    core Prometheus type is possible.
  - Live state not observed -> the operator fills the evidence block before
    any GO.
  - shared-pg connection limit (10): Recreate means a single pod.
    `max_open_conn: 4` is unchanged.
- Boundaries kept:
  - ZITADEL client and strict role mapping unchanged.
  - NetworkPolicies, the Authorization-strip middleware, tenant access and
    #1601 unchanged.
  - ADR-0001 Tempo-only unchanged.
