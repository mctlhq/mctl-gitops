# R2 backup isolation

Status: proposed. Stage 1 declares two empty buckets only. The
[restore runbook](../runbooks/restore.md) remains authoritative for current
recovery paths. No stage grants approval for the next one.

| Owner | Current location | Intended location | Recovery requirement |
| --- | --- | --- | --- |
| Vault | `vault-backup/vault-backups/` | unchanged | 30 daily Raft snapshots |
| Barman Cloud for shared-pg | `vault-backup/postgres-backups/shared-pg/` | `postgres-backup/postgres-backups/shared-pg/` | 14-day PITR window with continuous WAL |
| vmbackup | `vault-backup/victoria-metrics/` | `victoria-metrics-backup/victoria-metrics/` | One daily refreshed backup of 28 days of metrics |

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

1. Record the Barman catalog, system identifier, timeline history, first
   recoverability point, base backups and WAL boundaries. Confirm a healthy
   archive and a successful source restore. Keep the current archiver active.
2. Rehearse the installed plugin's archive checks against a seeded destination
   in isolation. Stop if it refuses the archive. Never bypass the safety
   check. Budget for a rolling restart and monitor replication and WAL disk
   headroom. Use a separate ObjectStore and credential with the same 14d policy.
3. Copy a consistent catalog with all required base data, metadata, timeline
   history and WAL. Repeat the delta while archiving continues. Coordinate
   around scheduled backup and retention jobs. Check for changes and verify
   integrity before switching. Restore to an isolated, newly bootstrapped
   cluster from the destination before approving the switch.
4. Switch the single WAL archiver through a separate reviewed PR. Record
   the last old and first new archived segments. Reconcile the tail without
   overwriting conflicts. Require continuous coverage across the boundary,
   a new successful base backup and a healthy ObjectStore recovery window.
   Test PITR before and after cutover, including replay from a pre-cutover
   base through the boundary. Verify application data and update the runbook.
5. On failure preserve both archives and monitor pending WAL. Before reverting
   the writer, reconcile all new WAL and history back to the original archive,
   verify continuity and recheck archive safety. Escalate any gap or conflict.
   A Git revert alone cannot restore missing segments.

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
