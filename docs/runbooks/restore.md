# Runbook: восстановление из бэкапов

Инвентарь stateful-состояния и проверенные процедуры восстановления.
Правило: **непроверенный бэкап считается отсутствующим** — каждая процедура
ниже имеет drill-вариант, который не трогает прод. Дату последнего drill
фиксировать в таблице внизу.

## Инвентарь

| Состояние | Где живёт | Бэкап | Куда | Retention | Переживает потерю кластера? |
|---|---|---|---|---|---|
| Postgres (9 tenant DB + backstage, argo, temporal, mctl-api audit) | CNPG `shared-pg` | barman + daily ScheduledBackup 02:00 | R2 `s3://vault-backup/postgres-backups/shared-pg` | 14d | да |
| Vault (все секреты платформы) | vault ns, raft | CronJob 03:00 | R2 `s3://<bucket>/vault-backups/` | 30 копий | да |
| Кластерное состояние k8s (etcd) | single CP node | k3s snapshot 12h local + S3 upload (включено 2026-08-15) | R2 `s3://mctl-etcd-snapshots/k3s-preview` | 28 копий (14d) | да |
| Метрики | VMSingle (28d retention) | vmbackup daily (сайдкар) | R2 `s3://vault-backup/victoria-metrics` | инкрементальная копия последнего снапшота | да |
| Логи | Loki | хранение сразу в R2 | R2 | 7d | да |
| Terraform state | R2 `mctl-terraform-state` | версионирование R2 | — | — | да |
| Forgejo (git.mctl.ai): репозитории, app.ini с SECRET_KEY | PVC `forgejo-data` | CronJob `forgejo-backup` 03:30; **ежедневный автоматический restore drill 05:00** (`forgejo-restore-drill`) | R2 `s3://forgejo-backup/forgejo-backups/` | 14 копий | да (БД — как Postgres) |
| mctl-agent tickets/webhooks/metrics | Postgres `mctl-agent` DB в shared-pg (`DATABASE_URL`) | через CNPG | — | 14d | как Postgres |

### Закрытый gap: бэкапы Postgres переведены с in-cluster MinIO на R2

До 2026-07 `barmanObjectStore` писал в MinIO на PVC этого же кластера — при
потере кластера пропадали и база, и её бэкапы. Теперь destination — R2
(креды: ExternalSecret `cnpg-backup-r2` ← Vault `platform/vault/r2-backup`).
Старые бэкапы в MinIO (`s3://postgres-backups/shared-pg`) удалены вместе с
самим MinIO (выведен из эксплуатации в 2026-10): PITR возможен только начиная
с первого базового бэкапа в R2 (одноразовый `Backup` CR `shared-pg-r2-initial`).

## 1. CNPG / Postgres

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
    destinationPath: s3://vault-backup/postgres-backups/shared-pg
    endpointURL: https://6a09f637d20e1f66a8e9d45ebe778058.r2.cloudflarestorage.com
    s3Credentials:
      accessKeyId:
        name: cnpg-backup-r2   # скопировать Secret в drill-namespace
        key: ACCESS_KEY_ID
      secretAccessKey:
        name: cnpg-backup-r2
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

Проверка:
```bash
kubectl create ns pg-restore-drill
# Копируются только два ключа. Копия через `get -o yaml | sed` переносит
# ownerReferences на ExternalSecret из platform-db, а ссылки на владельца
# между namespace недопустимы: GC может удалить такой Secret.
kubectl -n pg-restore-drill create secret generic cnpg-backup-r2 \
  --from-literal=ACCESS_KEY_ID="$(kubectl -n platform-db get secret cnpg-backup-r2 -o jsonpath='{.data.ACCESS_KEY_ID}' | base64 -d)" \
  --from-literal=SECRET_ACCESS_KEY="$(kubectl -n platform-db get secret cnpg-backup-r2 -o jsonpath='{.data.SECRET_ACCESS_KEY}' | base64 -d)"
kubectl apply -f restore-drill.yaml
kubectl -n pg-restore-drill wait cluster/shared-pg-drill --for=condition=Ready --timeout=15m
# При bootstrap через recovery CNPG создаёт пустую базу `app`, если её нет:
# в копии она лишняя, это ожидаемо.
# сверить данные: список БД + счётчики строк в паре ключевых таблиц
kubectl -n pg-restore-drill exec shared-pg-drill-1 -c postgres -- psql -c '\l'
kubectl -n pg-restore-drill exec shared-pg-drill-1 -c postgres -- \
  psql -d backstage -c 'select count(*) from catalog.final_entities;'
# какой base backup взят: LABEL в backup_label.old
kubectl -n pg-restore-drill exec shared-pg-drill-1 -c postgres -- \
  cat /var/lib/postgresql/data/pgdata/backup_label.old
# убрать за собой
kubectl delete ns pg-restore-drill
```

PITR: добавить в `recovery` блок `recoveryTarget: { targetTime: "2026-07-18 03:00:00+00" }`.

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

## 3. etcd / K3s (single control plane)

[OpenTofu](../../infrastructure/k3s-preview/kube.tf) sets `0 */12 * * *` and
`etcd-snapshot-retention: 28`. Expect 28 scheduled snapshots locally and 28
in R2 (`mctl-etcd-snapshots/k3s-preview`), roughly two weeks at steady state.
This is a count. Check timestamps and gaps separately. Exclude on-demand and
pre-upgrade snapshots from the count. Compare the latest scheduled name and
size across stores after the upload finishes.

### Read-only inventory

Use an explicitly selected, trusted kubeconfig. Inspect both locations, readiness
and creation times. An incomplete listing or a missing status is inconclusive.

```sh
kubectl get etcdsnapshotfiles.k3s.cattle.io -o custom-columns='NAME:.spec.snapshotName,CREATED:.status.creationTime,BYTES:.status.size,READY:.status.readyToUse'
```

Check the chosen remote object's metadata directly in R2. A successful upload
alone does not establish recoverability.

### Isolated restore drill

1. Prepare a disposable Linux VM with the matching K3s release and compatible
   etcdctl and etcdutl. Boot with no NIC, host shares, host sockets, durable
   disk or forwarded ports. Use RAM for all guest files. Check that only
   loopback exists and that no host storage is mounted. Test a synthetic
   round trip first. Never run a reset on an existing node during a drill.
2. On a trusted host, read a completed scheduled object and obtain the
   **original K3s server token** from an independent protected source.
   It decrypts bootstrap data. A kubeconfig or R2 credential cannot replace it.
   For the unrotated module-generated token the protected OpenTofu state is
   one possible source. Verify provenance for the snapshot date. Never print
   state, tokens or database values. Keep R2 credentials outside the VM.
3. Transfer the snapshot and token over a private, non-echoing channel.
   Verify length and SHA-256 across the transfer. For a raw etcd snapshot,
   verify its appended SHA-256 and run `etcdutl snapshot status`. For a K3s
   ZIP, test the archive and check the extracted snapshot separately.
   Retain the original ZIP as input to K3s. Stop on any failed check.
4. In the offline guest only, use a fresh data directory per pass. Supply
   the matching token in a mode-0600 file in guest RAM. Disable shell tracing.
   The example assumes the documentation address is assigned to loopback,
   with a local route and no external gateway. Run in a shell with arrays.

```bash
set -eu
set +x
umask 077
test "$(ls /sys/class/net)" = lo
test -s /token
: "${DRILL_DIR:?fresh absolute guest data path}" "${SNAPSHOT:?absolute guest snapshot path}"
test -s "$SNAPSHOT"
test ! -e "$DRILL_DIR"
mkdir -p "$DRILL_DIR/server"
cp /token "$DRILL_DIR/server/token"
K3S_TOKEN="$(cat /token)"
export K3S_TOKEN
test -n "$K3S_TOKEN"
args=(--data-dir="$DRILL_DIR" --cluster-init --etcd-s3=false --etcd-disable-snapshots
      --node-ip=192.0.2.10 --advertise-address=192.0.2.10 --bind-address=127.0.0.1
      --disable-agent --disable-controller-manager --disable-scheduler
      --disable-cloud-controller --disable-helm-controller --disable-kube-proxy
      --disable-network-policy --flannel-backend=none
      --disable=traefik,servicelb,local-storage,metrics-server,coredns)
k3s server "${args[@]}" --cluster-reset --cluster-reset-restore-path="$SNAPSHOT" >"$DRILL_DIR/reset.log" 2>&1
grep -q 'membership has been reset' "$DRILL_DIR/reset.log"
k3s server "${args[@]}" --write-kubeconfig="$DRILL_DIR/kube.yaml" >"$DRILL_DIR/server.log" 2>&1 &
server_pid=$!
```

5. Wait for the guest API `/readyz` using only the generated guest kubeconfig.
   Use etcdctl against loopback port 2379 with the guest's etcd client
   certificate, key and server CA under `$DRILL_DIR/server/tls/etcd`.
   Require endpoint health, one member, and a nonempty namespace inventory
   including `kube-system`. Inside the guest, compare counts and digests of
   full prefix reads for `/registry/{namespaces,deployments,statefulsets}/`
   across passes. Require successful reads before comparing. Publish only
   aggregate results. A mismatch needs investigation.
6. On the first restored instance only, run
   `k3s etcd-snapshot save --data-dir="$DRILL_DIR" --name=compressed --etcd-s3=false --etcd-snapshot-compress=true`.
   Verify the ZIP under `$DRILL_DIR/server/db/snapshots`. Stop the guest
   server and wait for it to exit. Repeat steps 4–5 with the ZIP and a
   different empty directory. Stop the second server and power off the VM.
   Keep logs, keys and snapshots out of Git and CI.

### Actual control-plane loss

Follow the [K3s restore procedure](https://docs.k3s.io/cli/etcd-snapshot)
on a fenced replacement with the original server token and matching production
configuration. Use a stopped service for the one-time cluster reset. For a
prefetched local file explicitly disable S3 during reset. Restart normally
without reset flags and with production backup settings. Verify API health,
worker reconnection, volume attachment and the next off-node backup.
The drill's disabled components are specific to the offline guest. For a
total cluster loss see the infrastructure recovery instructions and sections
2 and 1 for Vault and PostgreSQL recovery. The etcd snapshot contains
Kubernetes state and does not recover application volumes.

## 4. VictoriaMetrics

Раньше здесь стояло «опционально, потеря терпима — retention всё равно 3d». Оба
утверждения устарели. Retention 28d, и с 2026-09-06 на эти 28 дней завязана
скользящая SLI mctl-telegram и политика merge-freeze по бюджету ошибок
(`vm-rules/mctl-telegram-slo.yaml`, `docs/slo.md` в том репозитории): потеря
истории метрик — это потеря учёта бюджета, а не просто графиков.

Restore: `vmrestore -src=s3://vault-backup/victoria-metrics
-storageDataPath=/victoria-metrics-data` при ОСТАНОВЛЕННОМ vmsingle. `-src` —
это сам путь назначения бэкапа, без имени снапшота: vmbackup держит там
инкрементальную копию последнего снапшота, а не набор датированных.

**Дрилл ни разу не проводился** — в журнале внизу этого файла есть CNPG, Vault и
etcd, и нет VictoriaMetrics. До 2026-09-10 проводить было и нечего: сайдкар
vmbackup не отработал ни разу с момента появления в 2026-03 и не записал в R2 ни
одного объекта (#1071). Первый дрилл после того, как в
`s3://vault-backup/victoria-metrics/` появятся объекты со свежей датой.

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
| 2026-12-22 | Isolated etcd restore (#2224) | OK | K3s v1.34.12+k3s1, offline ARM64 Linux guest, etcd tools 3.6.14. Restored a scheduled R2 snapshot (00:00:02 UTC, 297,512,992 bytes), then restored a native K3s ZIP (18,962,590 bytes) created from the recovered instance into a second fresh data directory. Both passed API readiness, single-member etcd health and matching prefix digests (44 namespaces, 91 deployments, 6 statefulsets). The ZIP represents a new snapshot. Production compression, AMD64 node replacement, worker rejoin and application recovery were outside this drill. |
