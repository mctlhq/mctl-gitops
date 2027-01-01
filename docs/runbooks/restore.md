# Runbook: восстановление из бэкапов

Инвентарь stateful-состояния и проверенные процедуры восстановления.
Правило: **непроверенный бэкап считается отсутствующим** — каждая процедура
ниже имеет drill-вариант, который не трогает прод. Дату последнего drill
фиксировать в таблице внизу.

## Инвентарь

| Состояние | Где живёт | Бэкап | Куда | Retention | Переживает потерю кластера? |
|---|---|---|---|---|---|
| Postgres (9 tenant DB + backstage, argo, temporal, mctl-api audit) | CNPG `shared-pg` | barman + daily ScheduledBackup 02:00 | R2 `s3://postgres-backup/postgres-backups/shared-pg` | 14d | да |
| Vault (все секреты платформы) | vault ns, raft | CronJob 03:00 | R2 `s3://<bucket>/vault-backups/` | 30 копий | да |
| Кластерное состояние k8s (etcd) | single CP node | k3s snapshot 12h local + S3 upload (включено 2026-08-15) | R2 `s3://mctl-etcd-snapshots/k3s-preview` | 28 копий (14d) | да |
| Метрики | VMSingle (28d retention) | vmbackup daily (сайдкар) | R2 `s3://victoria-metrics-backup/victoria-metrics` | инкрементальная копия последнего снапшота | да |
| Логи | Loki | хранение сразу в R2 | R2 | 7d | да |
| Terraform state | R2 `mctl-terraform-state` | версионирование R2 | — | — | да |
| Forgejo (git.mctl.ai): репозитории, app.ini с SECRET_KEY | PVC `forgejo-data` | CronJob `forgejo-backup` 03:30; **ежедневный автоматический restore drill 05:00** (`forgejo-restore-drill`) | R2 `s3://forgejo-backup/forgejo-backups/` | 14 копий | да (БД — как Postgres) |
| Фото (пилот Immich): оригиналы и БД | Storage Box, PVC `data-photos-db-0` | CronJob `photos-offsite-backup` 04:40; чтение копии по воскресеньям | Backblaze B2, зашифровано restic | без удаления | да ([photos-pilot.md](photos-pilot.md#copy-outside-hetzner)) |
| mctl-agent tickets/webhooks/metrics | Postgres `mctl-agent` DB в shared-pg (`DATABASE_URL`) | через CNPG | — | 14d | как Postgres |

## 1. CNPG / Postgres

### Archive selection and cutover

Check the live Cluster plugin reference first. During reconciliation the
writer may still be using the previous ObjectStore.

| ObjectStore | Destination | Writer Secret | Vault KV v2 path |
| --- | --- | --- | --- |
| `shared-pg-postgres-r2` | `s3://postgres-backup/postgres-backups/shared-pg` | `cnpg-postgres-backup` | `secret/backups/postgres-backup` |
| `shared-pg-r2` | `s3://vault-backup/postgres-backups/shared-pg` | `cnpg-backup-r2` | `secret/platform/vault/r2-backup` |

On 2026-12-23, #3495 switched WAL to `shared-pg-postgres-r2`. The
first primary backup (#3496) reached consistency at 17:38:56 UTC.
For earlier targets, start from `shared-pg-r2` and include the dedicated
WAL tail whenever the original archive alone cannot reach the target.
For later targets, select a completed dedicated base that precedes the
target and verify the WAL tail. During the overlap preserve both
locations and credentials for the rollback procedure below. The 14-day
window must be verified before any separately approved retirement.

Barman appends `shared-pg/` to each destination. Before merging the
writer change, verify the dedicated ExternalSecret is Ready, private
bucket access is scoped, the target is empty, and the source is healthy.
Confirm overlap cost approval, disk headroom and two ready instances.
Avoid scheduled backup and retention runs. Record the system identifier,
timeline, last old WAL, first new WAL, times and backup IDs privately.
Reconcile listings again after in-flight uploads finish. Stop on gaps,
conflicts, archiving failures or an unexpected timeline.

After the first new segment is verified, submit this one-off Backup in a
separately approved GitOps change. Keep it out of the initial sync.
A completed standby backup can still require WAL from the old bucket.

```yaml
apiVersion: postgresql.cnpg.io/v1
kind: Backup
metadata:
  name: shared-pg-postgres-r2-initial
  namespace: platform-db
spec:
  cluster:
    name: shared-pg
  method: plugin
  target: primary
  pluginConfiguration:
    name: barman-cloud.cloudnative-pg.io
```

Confirm the selected instance was primary. Verify every required segment
from begin WAL onwards and restore to a later point using the new bucket
alone. Check replication, pending WAL and application rows. The regular
02:00 UTC schedule stays on `prefer-standby`.

For older targets use the original archive. For a target spanning the
switch, stage the original base, metadata and required WAL from both
buckets in isolated storage, including timeline history and partial files.
Verify system identifier, timeline ancestry, continuity and checksums.
Compare decompressed overlaps and reject conflicts. Point the drill at
that verified union with read-only credentials, the original server name,
explicit backup ID, target time and timeline. Verify rows before and after
the boundary. A catalog window alone does not prove recoverability.

For rollback, keep the new writer running while reconciling the new WAL
and history back under explicit approval. Never overwrite conflicts.
Verify the tail, revert only the Cluster reference via PR, then recheck
both archives for late segments and prove source-only recovery. A blind
revert can leave a gap. Preserve both stores and credentials until the
[retirement gates](../plans/r2-backup-isolation.md) pass and cleanup is approved.

### Drill (безопасно, не трогает прод)

Восстановить копию `shared-pg` в отдельный namespace из barman-архива:

```yaml
# scratch: restore-drill.yaml — namespace pg-restore-drill
# Since #2014 (2026-10-23) shared-pg backs up through the Barman Cloud Plugin,
# so the drill reads the archive through it as well: an ObjectStore in the
# drill namespace plus a plugin-backed externalCluster.
apiVersion: barmancloud.cnpg.io/v1
kind: ObjectStore
metadata:
  name: shared-pg-r2-drill
  namespace: pg-restore-drill
spec:
  configuration:
    destinationPath: s3://postgres-backup/postgres-backups/shared-pg
    endpointURL: https://6a09f637d20e1f66a8e9d45ebe778058.r2.cloudflarestorage.com
    s3Credentials:
      accessKeyId:
        name: pg-drill-readonly
        key: ACCESS_KEY_ID
      secretAccessKey:
        name: pg-drill-readonly
        key: SECRET_ACCESS_KEY
    wal:
      compression: gzip
---
apiVersion: postgresql.cnpg.io/v1
kind: Cluster
metadata:
  name: shared-pg-drill
  namespace: pg-restore-drill
spec:
  instances: 1
  # Тот же образ, что у shared-pg (cluster.yaml), вместе с digest.
  imageName: ghcr.io/cloudnative-pg/postgresql:17.11@sha256:70664ebcfa1100361b5bdc28bbf06fdbe08db2dc4ad7bd14de33c5e05fe8ea8e
  storage:
    storageClass: hcloud-volumes
    size: 40Gi
  # Ни spec.backup, ни spec.plugins с isWALArchiver намеренно: drill-кластер
  # промоутится на новый таймлайн и не должен писать его в архив прода.
  bootstrap:
    recovery:
      source: shared-pg
  externalClusters:
    - name: shared-pg
      plugin:
        name: barman-cloud.cloudnative-pg.io
        parameters:
          barmanObjectName: shared-pg-r2-drill
          # Объекты лежат под <destinationPath>/<serverName>/{base,wals}.
          serverName: shared-pg
```

Use an approved isolated drill environment with outbound integrations
disabled. Provision `pg-drill-readonly` there through a protected channel
with only the two keys referenced above and read access to the selected
archive. Confirm the context, namespace and storage cost before deploying.

```bash
# Use only a disposable drill environment with the namespace already prepared.
: "${DRILL_KUBECONFIG:?Set an isolated drill kubeconfig}"
: "${DRILL_CONTEXT:?Set the isolated drill context}"
drillctl() {
  kubectl --kubeconfig="$DRILL_KUBECONFIG" --context="$DRILL_CONTEXT" -n pg-restore-drill "$@"
}
drillctl apply -f restore-drill.yaml
drillctl wait cluster/shared-pg-drill --for=condition=Ready --timeout=15m
drillctl exec shared-pg-drill-1 -c postgres -- psql -c 'SELECT count(*) FROM pg_database WHERE datallowconn AND NOT datistemplate;'
drillctl exec shared-pg-drill-1 -c postgres -- psql -d backstage -c 'SELECT count(*) FROM catalog.final_entities;'
```

For PITR set `spec.bootstrap.recovery.recoveryTarget` before creating the
drill cluster. Use a verified `backupID`, `targetTime` in UTC and `targetTLI`
from the selected archive. Confirm the restore reached that target and
compare application data with expected results. Retire only the disposable
resources after recording evidence and receiving cleanup approval.

### Реальное восстановление

То же самое, но в namespace `platform-db` с именем нового кластера, затем
переключить приложения (Secret'ы `*-db-creds` пересоздаст CNPG managed roles,
rw-service имя поменяется — обновить values затронутых сервисов) — либо
восстановить под старым именем после удаления погибшего Cluster CR.

## 2. Vault

### Drill (локально, ничего не трогает)

```bash
aws s3 ls s3://<bucket>/vault-backups/ --endpoint-url <r2-endpoint> --region auto | sort | tail -1
aws s3 cp s3://<bucket>/vault-backups/<latest>.snap ./vault.snap \
  --endpoint-url <r2-endpoint> --region auto

# локальный vault в docker
docker run -d --name vault-drill --cap-add=IPC_LOCK -p 8200:8200 hashicorp/vault:1.18 \
  server -dev -dev-root-token-id=drill
export VAULT_ADDR=http://127.0.0.1:8200 VAULT_TOKEN=drill
vault operator raft snapshot restore -force vault.snap   # см. примечание ниже
# проверить, что секреты читаются:
vault kv list secret/platform/
vault kv get secret/platform/mctl-agents
docker rm -f vault-drill
```

Примечание: `-dev` использует inmem storage — для честного drill поднять vault
с raft-конфигом (single node) вместо dev-режима, иначе restore снапшота raft
не сработает. Минимальный конфиг: `storage "raft" { path = "/vault/data" }`,
`vault operator init -key-shares=1`, unseal, затем restore с `-force`.

Успех drill = снапшот скачивается, восстанавливается, KV-секреты читаются.

### Реальное восстановление

1. Новый Vault (helm-чарт из bootstrap), `vault operator init`, unseal.
2. `vault operator raft snapshot restore -force vault.snap` на активной ноде.
3. Unseal-ключи от **старого** Vault (снапшот несёт старые seal-ключи) — они
   обязаны храниться вне кластера. Убедиться, что это так, ДО того как
   понадобится.
4. Проверить: ESO ClusterSecretStore `vault-backend` снова Ready, ExternalSecrets синкаются.

## 3. etcd / k3s (single control-plane)

Снапшоты пишутся локально (`/var/lib/rancher/k3s/server/db/snapshots`) и
выгружаются в R2 `mctl-etcd-snapshots/k3s-preview` каждые 6h, retention 56
(`infrastructure/k3s-preview/kube.tf`, `etcd_s3_backup`; креды — R2-токен
`mctl-etcd-snapshots-k3s`, копия в macOS Keychain оператора, сервис
`mctl-r2-etcd-snapshots`). **Включено 2026-08-15** terraform apply'ем: k3s
перезапущен с `etcd-s3` конфигом, on-demand `k3s etcd-snapshot save` подтверждён
и в `etcd-snapshot ls` (`s3://...`), и независимым листингом бакета. До этой даты
S3 не был настроен (drill 2026-08-14: `s3 configuration was not set`) и etcd не
переживал потерю CP-диска.

### Проверка локальных снапшотов (drill)

```bash
# on the control-plane node, as root
ls -lh /var/lib/rancher/k3s/server/db/snapshots
sudo k3s etcd-snapshot ls
```

### Проверка S3 (после того как etcd_s3_backup реально попадёт в k3s config)

```bash
ssh <cp-node> sudo k3s etcd-snapshot ls --etcd-s3 \
  --etcd-s3-endpoint=<r2-endpoint> --etcd-s3-bucket=mctl-etcd-snapshots \
  --etcd-s3-folder=k3s-preview --etcd-s3-access-key=... --etcd-s3-secret-key=...
```

### Реальное восстановление (CP-нода погибла)

По k3s docs (datastore/backup-restore): на новой/пересозданной CP-ноде:

```bash
sudo k3s server --cluster-reset \
  --cluster-reset-restore-path=<snapshot-name> \
  --etcd-s3 --etcd-s3-endpoint=<r2-endpoint> \
  --etcd-s3-bucket=mctl-etcd-snapshots --etcd-s3-folder=k3s-preview \
  --etcd-s3-access-key=... --etcd-s3-secret-key=...
# после завершения — перезапустить k3s без флагов reset
sudo systemctl start k3s
```

Затем: воркеры переподключатся; PVC (hcloud-volumes) переподцепятся, если
ноды живы. При полной потере всех нод — сначала `terraform apply` заново
(см. `infrastructure/k3s-preview/README.md`, "Disaster recovery"), затем
restore Vault (§2) и Postgres (§1) — в этом порядке, т.к. ESO зависит от Vault.

## 4. VictoriaMetrics

Раньше здесь стояло «опционально, потеря терпима — retention всё равно 3d». Оба
утверждения устарели. Retention 28d, и с 2026-09-06 на эти 28 дней завязана
скользящая SLI mctl-telegram и политика merge-freeze по бюджету ошибок
(`vm-rules/mctl-telegram-slo.yaml`, `docs/slo.md` в том репозитории): потеря
истории метрик — это потеря учёта бюджета, а не просто графиков.

Use the bucket-scoped credentials and S3 endpoint from Vault
`secret/platform/victoria-metrics-backup` via a protected environment.
Check the timestamp of the last successful vmbackup and the completion
marker before restoring. Each destination holds one updated snapshot.
Use an empty isolated directory for a drill. For production recovery stop
VMSingle first and preserve the existing volume. vmrestore can remove files
from the destination.

```sh
EMPTY_RESTORE_DIR=$(mktemp -d "${RESTORE_PARENT:?}/vmrestore.XXXXXXXX") || exit 1
vmrestore -src=s3://victoria-metrics-backup/victoria-metrics \
  -customS3Endpoint="${S3_ENDPOINT:?}" -s3ForcePathStyle=true \
  -storageDataPath="${EMPTY_RESTORE_DIR:?}"
```

Verify readiness and historical queries including data older than 14 days.
During the cutover keep `s3://vault-backup/victoria-metrics` and its original
credential at `secret/platform/victoria-backup` as a fallback. Until the first
new production backup succeeds, the copied marker reflects transfer time.
Check the actual data horizon. Follow the
[rollback and retirement gates](../plans/r2-backup-isolation.md) before
resuming writes to the old prefix or retiring it.

## Порядок полного DR (кластер потерян целиком)

1. `terraform apply` (+ `bootstrap_argocd=true`) — голый кластер + ArgoCD.
2. Vault restore (§2) + unseal → ESO оживает.
3. ArgoCD синкает платформу из этого репо.
4. Postgres restore (§1) из R2.
5. Прогнать smoke: mctl-api `/healthz`, деплой тестового сервиса.

## Журнал drill'ов

Forgejo-том сюда не пишется: его drill идёт каждый день CronJob'ом
`forgejo/forgejo-restore-drill`, результат — `kube_cronjob_status_last_successful_time`
и алерты `ForgejoRestoreDrill*` (`backup-alerts.yaml`), подробности в `forgejo.md`.

| Дата | Что проверяли | Результат | Заметки |
|---|---|---|---|
| 2026-08-14 | CNPG restore | OK | Restored `shared-pg` into `pg-restore-drill` from R2 barman (`shared-pg-daily-20260814020000` lineage). Cluster Ready. `catalog.final_entities` count 55 matches prod. Namespace deleted after the drill. |
| 2026-08-14 | Vault restore | OK | Downloaded `vault-snapshot-20260814-030026.snap` (165KiB) from R2, raft restore `-force` into a throwaway in-cluster Vault, unsealed with production shamir keys, `kv list secret/platform/` readable. Job deleted. |
| 2026-08-14 | etcd snapshot ls | PARTIAL | Local snapshots present on CP (`etcd-snapshot-mctl-preprod-control-plane-fsn1-bnt-*`, ~105MiB, last 2026-08-14 12:00, ~12h cadence). `k3s etcd-snapshot ls --etcd-s3` failed: `s3 configuration was not set`. R2 listing with in-cluster backup creds: AccessDenied / NoSuchBucket. Off-cluster etcd backup is not live. |
| 2026-08-15 | etcd S3 enablement | OK | `terraform apply` delivered `etcd_s3_backup` onto the CP. On-demand `k3s etcd-snapshot save` showed `s3://mctl-etcd-snapshots/k3s-preview/...` in `etcd-snapshot ls`; object confirmed by an independent R2 listing (50.6 MB). Closed gitops#841. Full restore drill still outstanding. |
| 2026-08-16 | etcd snapshot → R2 | OK | Off-cluster etcd backup подтверждён живым. `kubectl get etcdsnapshotfile`: 17 снапшотов, из них 6 с `spec.s3`, все `readyToUse: true`, по расписанию каждые 6 часов (18:00 / 00:00 / 06:00 / 12:00), последний 2026-08-16T12:00:02Z. Закрывает PARTIAL от 2026-08-14, где `--etcd-s3` отдавал `s3 configuration was not set` (включено 2026-08-15, gitops#841). **Проверено наличие снапшотов в S3, не восстановление из них** — полноценный etcd restore drill остаётся непройденным. |
| 2026-10-19 | CNPG restore (R2) | OK | First drill of the R2 lineage (backups moved off MinIO in 2026-10). Restored `shared-pg` into `pg-restore-drill` from `s3://vault-backup/postgres-backups/shared-pg` on operator 1.27.1, image 17.11, in 5 min (21:11:29Z to 21:16:32Z), with WAL replayed to about 21:15Z. All 25 prod databases are present with the same size and table count; the extra empty `app` is created by the recovery bootstrap. Namespace and volume deleted after the drill. |
| 2026-10-23 | CNPG restore (Barman Cloud Plugin) | OK | First drill after the switch to the Barman Cloud Plugin (#2014) on operator 1.30.1, plugin 0.15.1. Restored `shared-pg` into `pg-restore-drill` through a plugin-backed externalCluster in 2.5 min (08:28:56Z to 08:31:25Z). The base used was the first plugin-written backup `20261023T071832` (`backup_label.old`), with WAL replayed up to the drill start. All 25 prod databases are present with sizes within 0.6% of prod; `catalog.final_entities` 68 = prod. The drill promoted to timeline 18 and the R2 archive has no `00000012` history or segments, so it wrote nothing back. Namespace and volume deleted after the drill. |
| 2026-12-23 | VictoriaMetrics before cutover | OK | Isolated restores of the original and staged snapshots matched across 740 data files and three historical query dates. The staged copy is from the previous backup cycle. |
| 2026-12-23 | PostgreSQL before and across #3495 | OK | PITR at 16:54 UTC used the original archive. PITR at 17:18 UTC used the same base and consecutive WAL from both archives. Verified matching system ID, timeline and segment positions. |
| 2026-12-23 | PostgreSQL dedicated archive (#3496) | OK | PITR at 17:38:58 and 17:45 UTC used only the dedicated credential, primary base and subsequent WAL. Each isolated PostgreSQL restore paused without promotion, found 27 connectable non-template databases and verified a nonempty Backstage catalog. |
