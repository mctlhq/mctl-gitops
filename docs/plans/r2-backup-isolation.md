# R2 backup isolation

Status: both buckets provisioned. VictoriaMetrics writes to its new bucket
(#3491). PostgreSQL and Vault still share the original bucket. The
[restore runbook](../runbooks/restore.md) remains authoritative for current
recovery paths. No stage grants approval for the next one.

| Owner | Current location | Intended location | Recovery requirement |
| --- | --- | --- | --- |
| Vault | `vault-backup/vault-backups/` | unchanged | 30 daily Raft snapshots |
| Barman Cloud for shared-pg | `vault-backup/postgres-backups/shared-pg/` | `postgres-backup/postgres-backups/shared-pg/` | 14-day PITR window with continuous WAL |
| vmbackup | `victoria-metrics-backup/victoria-metrics/` | `victoria-metrics-backup/victoria-metrics/` | One daily refreshed backup of 28 days of metrics |

Preserve all relative paths, including Barman's server-name directory.
VictoriaMetrics retention feeds three 28-day Telegram compliance rules and
two API server rules with 30-day lookbacks. Halving retention truncates those
windows. See [monitoring values](../../platform-gitops/bootstrap/templates/observability/monitoring.yaml)
and [Telegram SLO rules](../../platform-gitops/infra-components/observability/vm-rules/mctl-telegram-slo.yaml).

## 1. Review the account plan

Use the [account root](../../infrastructure/cloudflare/account/r2.tf) and
its existing create map. Require a full refreshed plan with exactly two
creates under `cloudflare_r2_bucket.this`, matching the destination names
above, Standard storage, EEUR location hint and default jurisdiction.
Reject imports, replacements, updates, deletes or unrelated actions.
Keep `prevent_destroy`. Leave public domains, public development URLs,
object expiration, tokens and writers untouched. Stop before apply.

After separate approval, verify both buckets are empty and private and the
next account plan converges. If provisioning is partial, reconcile state
before retrying. Leave provisioned buckets empty on rollback. Removing a
managed entry could plan a destroy.

## 2. Budget and access gates

Before any data transfer, reconcile a paginated inventory with the current
bill, ongoing traffic and free Class A/B headroom. Estimate overlap from
daily peak bytes, including retries and multipart operations. At the
December 2026 inventory, retaining a second 25 GB for one day adds about
0.83 GB-month before account rounding. Stale source prefixes can remain
billable indefinitely after a writer moves. Check
[R2 pricing](https://developers.cloudflare.com/r2/pricing/) again and require
separate approval for any additional spend. Migrate one service at a time.

Review account-wide grants. Use distinct bucket-scoped write identities,
separate Vault entries and ExternalSecrets per writer. Keep recovery
credentials available independently of the cluster and Vault. Use temporary
source-read and destination-write permissions for transfer. No mirror with
deletion. Preserve manifests, sizes and checksums privately. A failed page,
missing marker or checksum mismatch blocks cutover. Rehearse on isolated
storage with production writes and outbound integrations disabled.

## 3. VictoriaMetrics first

1. Wait for a successful daily backup. Coordinate a stable copy window
   between updates. Inventory the source before and after copying. Retry if
   it changed. Verify all parts before publishing the completion marker.
2. Run vmrestore into an empty isolated directory. Start an isolated reader
   and compare historical queries, including samples older than 14 days,
   with the source at the snapshot time.
3. In a separate PR switch the sidecar to a new ExternalSecret and restart
   it in a maintenance window so its environment is refreshed. Verify the
   next incremental run, the destination marker and the freshness alert.
   Update recovery instructions with the actual cutover time and both paths.
4. If validation fails, keep both copies. Before cutover keep the original
   writer. After cutover preserve the last good snapshot and verify the
   source data before resuming the old writer, which updates its target in place.

## 4. PostgreSQL after a successful rehearsal

### Source rehearsal on 2026-12-23

The ObjectStore reported a recovery window starting at 2026-12-09
02:03:45 UTC. Use its serverRecoveryWindow for plugin backups. The Cluster
backup timestamps still referred to October. The R2 catalog had 15 DONE
backups matching the running system identifier and one old FAILED metadata
record. The 1,654 segment names on timeline 17 covered all successful
backup boundaries without gaps. This listing does not verify every payload.

In a network-disabled container using the production PostgreSQL 17.11
image, the Dec 23 base reached consistency and replayed into the following
segment. Recovery paused at the 02:10 UTC target. The last replayed commit
was at 02:09:59.764834 UTC. The catalog was readable and the Backstage
check returned rows. Include timeline history in every recovery bundle.
Omitting it failed recovery on timeline 17. No production writer changed.

### Archive safety gate

The v0.15.1 sidecar's Barman 3.20.1 archive check against an isolated S3
fixture accepted an empty prefix and rejected a single synthetic WAL with
`Expected empty archive`. The [plugin decision](https://github.com/cloudnative-pg/plugin-barman-cloud/blob/v0.15.1/internal/cnpgi/common/wal.go#L231-L254)
depends on the operator request or marker. This test did not exercise a
live operator transition. Do not pre-seed the active destination or disable
the check. Barman appends the server name to the configured destination,
so the actual keys start with `postgres-backups/shared-pg/shared-pg/`.

### Proposed empty destination transition

1. Rehearse the complete transition on a disposable cluster with synthetic
   writes, matching operator and plugin versions. Verify successful archive
   checks, a rolling restart, replication, WAL disk headroom and rollback.
   Test recovery across both prefixes before requesting production approval.
2. Before any switch, verify the old catalog and all required WAL, including
   history. Ensure no retention worker or lifecycle rule can prune the old
   archive during overlap. Verify private access, an empty destination,
   independent recovery credentials and budget approval for the full overlap.
3. In a separate reviewed PR use a dedicated ExternalSecret and ObjectStore
   with 14d retention and destination `s3://postgres-backup/postgres-backups/shared-pg`.
   Keep a single WAL writer. Record the final old and first new segments,
   system identifier and timeline. Check continuity, archive health and
   replication. Take and restore a new base backup promptly.
4. Keep the original archive intact. Until the new window is complete,
   recovery may require a base from the old bucket and WAL from both.
   Rehearse a verified union in isolated storage only. Validate system
   identifier, timeline ancestry and decompressed checksums for overlaps.
   Stop on any gap, conflicting file or unreadable listing. Test PITR on
   both sides of the switch from an old base and verify application data.
   Record the boundary and tested recovery instructions in the runbook.
5. Before rollback reconcile the new WAL and history into the original
   archive under explicit approval. Verify continuity and archive safety
   before resuming the original writer. A Git revert alone loses coverage.
6. Require a full independently restorable 14-day window in the new bucket,
   including a restore near the oldest required point, before considering
   retirement. Elapsed time alone is insufficient.

## 5. Vault and retirement

Keep the Vault CronJob, prefix and 30-copy policy. PostgreSQL and Vault
currently share one credential. Rotate it only after PostgreSQL no longer
depends on it. Verify a successful Raft snapshot and isolated restore.
Confirm each writer is denied access to the other buckets and remove
temporary grants under a separate approval.

Record evidence, recovery points and rollback locations in the runbook.
Do not retire source data until the new recovery window is proven, all
restore tests pass and the owner approves an exact inventory for cleanup.
Never expire the entire shared bucket or its Vault prefix.
