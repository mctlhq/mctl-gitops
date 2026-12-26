# ADR 0006 — Storage for new applications

**Proposed · 2026-12-23.** This proposal covers new services and new storage
requests in existing services. It changes no live workload, permissions,
retention, billing or admission policy.

## Context

A small file can require a whole block volume. In the current environment a
PVC requesting 1 GiB can bind to a 10 GiB persistent volume. The PVC still
requests 1 GiB. Use the bound capacity and provider billing units when
estimating cost. Each replica of a StatefulSet may own another claim.
GitOps pruning can destroy the underlying disk when it removes a claim. A
small file can be essential to authorization, delivery or recovery. Byte
count alone tells us little about its value.

## Decision proposed

Classify each kind of state independently before adding storage. Start with
the recovery requirement and the trust boundary.

| State | Default | What to verify |
| --- | --- | --- |
| Settings, layouts, subscriptions, deduplication and transactional records | A service database on shared-pg | Dedicated login, restricted database access, connection budget, migrations and restore |
| Credentials and encryption keys | Vault, delivered through the workload's scoped identity | Rotation, revocation and independent recovery of required key versions |
| Rebuildable cache, scratch space and disposable checkouts | Size-limited emptyDir with ephemeral-storage requests and limits | Rebuild from a trusted source within the startup budget on a different node |
| Event delivery | Existing Valkey Streams where isolation and delivery semantics fit | Persistence, bounded retention, acknowledgements and duplicate handling. Test outbox replay after restart and failover, including lost stream entries |
| Large objects and independent backup copies | Private object storage with scoped credentials | API compatibility, access boundaries, versioning, lifecycle and restore cost |
| Filesystem-dependent workloads, specialized databases and independent failure domains | Justified persistent volume or dedicated service | Access mode, topology, durability, recovery time and lifecycle |

Use the internal Service endpoint under [ADR 0005](0005-edge-independence.md).
Scope shared-pg access to the service's database through role privileges and
connection rules. Keep administration and schema changes out of the runtime
role where possible. Test denial against another database. Set a connection
limit across replicas and jobs. Include the extra WAL and backup load in
capacity planning. A shared physical PITR restores a cluster. To recover one
service, restore separately and extract its data without rewinding neighbors.

For shared services use a dedicated runtime identity. In an isolated
rehearsal, test allowed operations on owned data and explicit denials on
another service's synthetic data. For Valkey, cover stream reads, appends,
trimming, deletion and consumer group management. Include object listing,
reads, writes and deletion across storage boundaries for object stores.
Connection failures and missing fixtures cannot establish denial.

Keep secrets out of Git, logs and plaintext application exports. For mutable
credentials that must commit with application data, document the exception,
use authenticated encryption with keys held separately and test recovery
after rotation. A credential or a key that can decrypt a backup needs its
own access review.

A checkout that also records a trusted revision or an authorization generation
is only disposable once those records survive independently. On missing or
unverifiable continuity, deny access until recovery. Never infer an empty
database, an unused volume or safe replay from a failed observation.

## Evidence for new claims and capacity changes

Apply the same review before increasing existing claims, replica counts
or storage tiers. Record current, proposed and incremental costs. Check
provider and driver expansion support, downtime and rollback constraints.
Do not assume that a size increase can be undone in place.

Include this short record in the service PR or link its runbook.

- Owner, data class, source of truth and why the defaults above cannot meet
  the workload's requirements.
- Requested and minimum provisioned size, expected growth, replica count,
  location, access mode and behavior on rescheduling or loss of a node.
- Monthly estimate with currency and tariff date. Calculate two inventories.
  For the current baseline use billed capacity where available. Otherwise
  use verified provider allocation or estimate from the observed PV capacity
  and applicable minimum. Keep pending requests in the proposed inventory.
  If neither billing nor allocation can be established, report an unknown
  baseline and unknown delta. Never infer savings from a pending resize.
  For each proposed volume use a provider quote for the target configuration
  or estimate from the maximum of proposed request, target minimum and any
  retained physical capacity (including known current allocation for an
  in-place resize). Convert units before comparison and round up per volume
  to the applicable billing increment. Use each scenario's own rates.
  For example, expanding from 10 to 20 billable units at an unchanged
  monthly rate of P per unit increases the monthly charge by (20 − 10) × P. For a new unbound claim without a quote,
  label the request-based estimate a lower bound. This rule never
  substitutes for evidence of current allocation. Record any
  missing evidence explicitly and verify billing before claiming savings.
  Sum units times the applicable price across all claims.
  Include backups, operations, transfer and temporary
  overlap separately. Label unknown costs and obtain approval before spending.
- Acceptable data loss and downtime, backup access and retention, restore
  validation, capacity alerts, and an owner for incident response.
- For StatefulSets, record effective PVC retention on scale-down and
  deletion (both `whenScaled` and `whenDeleted`). Include retained claims
  from previous replicas in ongoing costs. Check GitOps prune behavior
  separately. If a claim is removed, the bound PV's reclaim policy governs
  the next step. Inspect each PV since changes to the StorageClass are
  not retroactive. Document provider protection, rollback and explicit
  retirement approval.

For example, three replicas each requesting 1 GiB on a 10-unit minimum
consume at least 30 billable units. Replication does not protect against a
bad write replicated to every copy.

## Migration and rollout

Existing claims stay in place. Before switching an existing workload, verify
a separate restore and protect the source from pruning. Before fencing
writers, verify both live StatefulSet retention settings, claim owner
references and PV reclaim policies. Stop if scale-down or controller
removal could garbage-collect source claims, or if protection is unknown.
Require independently reviewed safeguards before proceeding.
Fence all writers, including scheduled jobs. Test that each fence survives
a workload restart and Argo CD reconciliation. Verify a final consistent
source inventory and import with integrity checks. Before enabling writes,
restart the application against the destination and verify representative
reads against that inventory under the actual runtime role. Include
authorization boundaries and required key access. Rehearse writes and
rollback in isolation. Block cutover on missing or failed checks. Monitor the fence and check for unexpected writes
throughout migration, observation and any rollback. If exclusivity is lost
or uncertain, stop both sides and reconcile divergent data before resuming.
On success, keep the destination as sole writer and retain the fenced
source through an agreed observation window. If rollback is needed after
cutover, fence the destination and verify reverse transfer of all new
writes. Apply the same application read, authorization and key checks
under the source runtime role against the recovered checkpoint before
reopening source writes. Keep the destination fenced after rollback and
monitor for divergent writes. On uncertain recovery, keep both
sides fenced and escalate to the service owner. During observation,
restore a post-cutover destination backup in isolation without the source,
its credentials or any dependency scheduled for retirement. Verify migrated
records and subsequent writes against a checkpoint at the recovery point,
including key recovery and application reads within the agreed recovery
objectives. Block retirement on missing or failed evidence. Require a
successful observation window and separate reviewed approval to retire
the old source.

Start with human review. A later PR may update service templates, onboarding
and CI to report new claims, capacity changes and estimated costs. Cover raw PVCs and claim
templates, compare rendered base and head, and report unavailable inputs as
unknown. Test an unchanged service and a deliberate new claim and an expansion. Do not block
unrelated changes to existing storage or silently provision a database.

## Consequences

Shared infrastructure reduces minimum allocations and increases coupling
during outages and restores. File-based applications may need real engineering
to move state. Keep a dedicated volume when that risk exceeds the expected
benefit. Revisit the decision when access boundaries, load or recovery goals
change.
