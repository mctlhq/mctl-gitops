# Preprod control plane — accepted residuals

The platform runs on a single k3s cluster (`mctl-preprod`): 1 control-plane
node + 3 workers. There is no separate production cluster. This runbook
records the availability and encryption residuals that SOC review left
accepted, and the controls that *are* in git.

## F11 — single control plane (accepted)

A second control-plane node is deferred until demand justifies it.
Losing the CP node takes down the API server until
Terraform rebuild + restore (`docs/runbooks/restore.md`).
Failure-path checklist and monitoring status:
`docs/runbooks/control-plane-failure-paths.md`.

Compensating controls in place:

- OS auto-upgrade is **off** (`automatically_upgrade_os = false` in
  `infrastructure/k3s-preview/kube.tf`) so kured cannot drain the only CP.
- PodDisruptionBudgets `minAvailable: 1` on **mctl-api**, **Argo CD server**,
  and **Argo CD repo-server**. Traefik already runs 3 replicas with
  `maxUnavailable: 33%` (desiredHealthy 2); that budget is pinned in
  `extra-manifests/traefik-helmchartconfig.yaml.tpl` and must not be
  weakened to `minAvailable: 1`.
- Replica counts are not raised by this control. A 1-replica PDB with
  `minAvailable: 1` allows 0 voluntary evictions (drain/kured). Rolling
  updates still work: Deployments delete pods directly; PDBs only gate the
  Eviction API.

### If the control-plane node dies

1. Rebuild the cluster from `infrastructure/k3s-preview/`
   (`README.md` "Disaster recovery").
2. Restore Vault, then Postgres, in that order — ESO depends on Vault
   (`docs/runbooks/restore.md`).
3. Restore etcd from R2 (`s3://mctl-etcd-snapshots/k3s-preview`). Off-cluster
   snapshots have been live since 2026-08-15 (gitops#841).
   Procedure: `docs/runbooks/restore.md` §3. A full restore *drill* has not
   been run — presence in S3 is confirmed, not a throwaway-cluster restore.

Do not add a second CP node from this runbook.

### Etcd snapshot alerts

K3s takes an etcd snapshot every 12 hours (`etcd-snapshot-schedule-cron` in
`infrastructure/k3s-preview/kube.tf`), writes it to the control-plane disk
and uploads it to R2. K3s has no snapshot metric. It keeps one cluster-scoped
`ETCDSnapshotFile` record per snapshot and per store, and kube-state-metrics
turns those records into series (config under `kube-state-metrics:` in
`platform-gitops/bootstrap/templates/observability/monitoring.yaml`):

| Series | Value | Source field |
|---|---|---|
| `k3s_etcdsnapshot_created_timestamp_seconds` | unix time the snapshot was taken | `status.creationTime` |
| `k3s_etcdsnapshot_ready` | 1 usable, 0 failed | `status.readyToUse` |
| `k3s_etcdsnapshot_size_bytes` | snapshot size | `status.size` |

Labels: `etcdsnapshotfile` (record name), `snapshot_name`, `snapshot_node`,
`location` (`file://...` for the local copy, `s3://...` for R2).

The rules are in `vm-rules/backup-alerts.yaml`. Both carry a `storage` label
(`s3` or `local`) and both page Telegram.

| Alert | Meaning | Severity |
|---|---|---|
| `EtcdSnapshotStale` | The newest usable snapshot seen in that store in the last 45 minutes is over 13 hours old, for 10 minutes. A failed snapshot or upload is not counted, however recent. | critical for `s3`, warning for `local` |
| `EtcdSnapshotMetricAbsent` | Monitoring has seen no usable snapshot in that store for 30 minutes without a break. The state is unknown, not bad. | warning |

`EtcdSnapshotStale` looks back 45 minutes so that gaps in the readings do not
restart its timer: a store that alternates between stale and unreadable still
fires it. A gap of 30 minutes or more fires `EtcdSnapshotMetricAbsent`.

**Quiet is not instant proof of a fresh snapshot.** Neither alert fires before
its condition has held for 10 or 30 minutes, so a pair that is quiet but
pending, or that has just been loaded (new rules, vmalert restarted without
its state), says nothing yet. Once the rules have been evaluated for at least
30 minutes, a quiet pair means that a usable snapshot was read within the last
30 minutes or so, and that the newest one seen was at most about 13 hours 10
minutes old. To know the state right now, list the records (step 1 below).

**`EtcdSnapshotStale` resolving is not always a recovery.** It also resolves
45 minutes after the last usable record disappears from view: the readings
stopped, or in a long outage K3s retention pruned the last good record.
`EtcdSnapshotMetricAbsent` for the same `storage` is firing by then. Although
its severity is only warning, treat that handoff from a critical `s3` alert as
the same incident getting worse. The store has recovered only when both alerts
are clear and a fresh record is listed with `READY` true.

`EtcdSnapshotStale`:

1. List the records and look at the newest ones per store:
   `kubectl get etcdsnapshotfiles.k3s.cattle.io -o custom-columns='NAME:.metadata.name,CREATED:.status.creationTime,READY:.status.readyToUse,ERROR:.status.error.message'`
2. A recent record with `READY` false: the snapshot or the upload failed, and
   `ERROR` says why. For `storage="s3"` with fresh local records, suspect the
   R2 token or endpoint (`etcd_s3_backup` in `kube.tf`).
3. No recent record at all: the schedule did not run. On the control-plane
   node read `journalctl -u k3s | grep -i snapshot`.
4. After the cause is fixed, take a snapshot by hand on the control-plane node
   (`sudo k3s etcd-snapshot save`) and check that both a `local-` and an `s3-`
   record appear with `READY` true. The alert clears on the next evaluation.

`EtcdSnapshotMetricAbsent`:

1. Check whether the records exist: the `kubectl get` above. If they do, with
   `READY` true, the gap is in monitoring, not in the backups.
2. kube-state-metrics: is the pod running, and does its log name
   `etcdsnapshotfiles` in a list or watch error? A `forbidden` there means the
   `k3s.cattle.io` rule is missing from its ClusterRole.
3. Query `k3s_etcdsnapshot_ready` in Grafana. No series at all: the custom
   resource config is not loaded or the scrape is failing. Series present but
   none with value 1 for the store: no record is known to be usable, which is
   not the same as every record having failed. A record with value 0 failed. A
   record that has a `k3s_etcdsnapshot_created_timestamp_seconds` series but
   no `k3s_etcdsnapshot_ready` one has an unread state. Decide from `READY`
   and `ERROR` in the `kubectl get` above; if every record there is failed,
   continue with the `EtcdSnapshotStale` steps.
4. Only `storage="s3"` absent while `local` is fine: this alone does not say
   why. Either no `s3-` record exists (K3s may be running without its S3
   settings, so nothing is uploaded), or the records exist but none is ready
   (uploads fail), or their readiness could not be read. Run the `kubectl get`
   above and look at the `s3-` records before concluding; only if there are
   none, compare the node's K3s config with `etcd_s3_backup` in `kube.tf`.

These alerts run inside the cluster they watch. If the whole cluster or its
alerting stack is down, nothing fires (failure path `alerting-path-loss`,
[#2220](https://github.com/mctlhq/mctl-gitops/issues/2220)). They also say
nothing about whether a snapshot restores; that is the restore drill in
`docs/runbooks/restore.md`.

## F15 — Vault east-west TLS (accepted residual)

Vault's Raft listener is `tls_disable = 1`. Edge TLS already terminates at
Traefik (`https://secrets.mctl.ai`, cert-manager). In-cluster clients
(ESO, workflows, backups) speak `http://vault.vault.svc:8200`.

Enabling a TLS listener is **not** a contained gitops change: it requires
internal certs for `vault-0/1/2`, flipping `retry_join` to `https`, and
updating every in-cluster `VAULT_ADDR`. A botched rollout splits Raft
quorum. Deferred until a customer asks, with the existing ingress TLS as
the compensating control.

`AUDIT_DB_URL sslmode=require` to CNPG is live in `mctl-api.yaml` (F15
partial). Vault east-west TLS is the remaining hole, not Postgres.

## F20 — Kubernetes API audit

Policy file: `infrastructure/k3s-preview/audit-policy.yaml`.

- Secrets: Metadata only (no bodies).
- TokenReview/TokenRequest: Metadata only (bodies carry bearer tokens).
- SubjectAccessReviews: RequestResponse.
- Catch-all: Metadata.
- Logs live on the CP node at `/var/lib/rancher/k3s/server/logs/audit.log`
  (30-day rotation via `audit-log-maxage=30`, 100MiB files, 10 backups).
  Promtail ships only the live `audit.log` to Loki as
  `{job="kube-apiserver-audit"}` (Loki retention applies, 14d default); rotated
  backups stay on the node. After a rollout, confirm the stream is non-empty:
  an absent stream means the read was denied, not that nothing happened.

From-zero rebuilds write the file in `preinstall_exec` and pass
`kube-apiserver-arg` via `control_planes_custom_config`. On the live
cluster the file must exist **before** a terraform apply that adds those
args, or the apiserver will refuse to start.

### All apiserver args live in config.yaml, never in config.yaml.d

`control_planes_custom_config` is the only place for `kube-apiserver-arg`
(audit and the ZITADEL OIDC flags of #1881). Do not add a drop-in under
`/etc/rancher/k3s/config.yaml.d/` with the same key: k3s lets a drop-in's
list **replace** the list from `config.yaml` (only a key spelled
`kube-apiserver-arg+` appends), so every arg Terraform writes silently stops
applying while the plan and apply look clean.

That happened once. The audit args were first rolled out by hand on
2026-08-15 as `config.yaml.d/audit.yaml`. When the OIDC flags were applied on
2026-10-14 the apiserver came up with the drop-in's five audit args and none
of the OIDC ones. The drop-in was moved to
`/root/k3s-audit-dropin-2026-08-15.yaml.bak` and k3s restarted.

Check what the apiserver actually runs with, not what the file says
(`k3s.io/node-args` on the Node does not show it reliably either):

```bash
ssh root@<cp> "journalctl -u k3s --since -10min --no-pager \
  | grep 'Running kube-apiserver' | tail -1 \
  | grep -o -E -- '--(oidc|audit)-[a-z-]+=[^ ]+'"
```

## F9 — Vault JWT for GitHub Actions (live)

`auth/jwt` is mounted. Role `github-actions` is live. GHA `build-image.yaml`
logs in with OIDC (`permissions.id-token: write`). Confirmed end to end on
2026-08-15 (`infrastructure/k3s-preview/cluster-bootstrap/vault-config/README.md`).
Do **not** `vault auth enable jwt` again and do not widen the provisioner.

## F18 — PSS restricted / cosign (deferred)

Out of scope. PSS stays `enforce=baseline`. Cosign/admission is deferred.
