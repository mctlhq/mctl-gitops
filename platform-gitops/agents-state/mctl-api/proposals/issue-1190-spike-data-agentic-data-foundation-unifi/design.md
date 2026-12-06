# Design: issue-1190-spike-data-agentic-data-foundation-unifi

This is revision R4. It supersedes R3 (`f87e69b0`, on HOLD) as one whole package. It keeps the R2
assertion identity and replay fix and the measurement fix from PR mctlhq/mctl-gitops#3063 (not
independently reviewed), keeps the R3 semantic-layer scope, and applies R4-P2-01 to R4-P2-07 and
R4-P3-01 to R4-P3-05. The scope stays research only, and the grant covers S0 only.

Status words used here:
- PLANNED: a test that is specified but has not run.
- UNMEASURED: a result cell with no data yet.
- VERIFIED_CODE: read in source at the pinned SHA.
- DESIRED_STATE: read in a gitops manifest.
- HISTORICAL: an R2 or R3 observation, not re-observed in R4.

## Current state

### Pins (observed in this R4 run, 2026-11-30)
| Repo | Commit | License | Lockfile at that commit | How read |
|---|---|---|---|---|
| mctl-api | `bd3dd7ea0a235097cec8bcb7e6932abfa9a3b80c` | n/a | `go.sum` | local read-only shallow clone |
| mctl-gitops | `6598e6acc35ed28bb95be44c814870e554af9f4b` | n/a | n/a | `$MCTL_GITOPS_ROOT` checkout |
| mctl-agents | `cbecc0678ff55f86e5baf3c9846967cebcdb2e49` | Apache-2.0 | not checked | read-only GitHub API |
| mctl-telegram | `f0293c0b0b0c45d19dc99b7369c55ef5b2c0caee` | Apache-2.0 | not checked | read-only GitHub API |
| mctl-docs | `c63588bf3c3779494df299487c6761cd71738836` | Apache-2.0 | not checked | read-only GitHub API (unchanged since R2) |
| .github | `a35d84ea2402ee672c34d13e64b44bc4615e87a7` | none declared | n/a | read-only GitHub API (SHA only) |
| NVIDIA/auto-ontology | `e9d9797d17032fdace0af69a4987c83908da7f35` | Apache-2.0 | `uv.lock` present (blob `b3ca505b`) | API contents |
| NVIDIA/auto-ontology-eval | `7eba11ea9c1986c55be9c9acae12b76d57161e98` | Apache-2.0 | `uv.lock` present (blob `19bd5ba4`) | API contents |
| apache/ossie-converters | `f216d38a86fbcf969deb0d4d43d28d7c92d0de8e` | Apache-2.0 | no root lockfile; `nvidia/uv.lock` present (blob `705efb5b`) | API contents |
| getzep/graphiti | `343a7bb1fa950946a3c43ebbdf5bffeb00ff843e` | Apache-2.0 | `uv.lock` present (blob `f7590041`) | API contents |
| oxigraph/oxigraph | `437cbb39be60d1101cc36bbd62e8874af6d10e67` (main); latest release `v0.5.13` at `2837810c` | Apache-2.0 | `Cargo.lock` present | API contents and releases |
| apache/jena | `0258ea9a161b0b9844ccd1447cad993aaffe623f` (main); tag `jena-5.6.0` at `213d0a2c` exists | Apache-2.0 | Maven `pom.xml` (no lockfile concept; S2 records the resolved dependency tree) | API contents and tags |

Notes on the pins:
- Upstream pins moved after R3. The R3 SHAs (`086b25ec`, `871bb924`, `ad1905ef`, `486233b6`) are
  HISTORICAL.
- The "latest" release of Apache Jena / Fuseki 2 was not determinable from the tags API: it lists
  tags alphabetically and has no GitHub release. It is UNKNOWN, and `jena-5.6.0` is only observed to
  exist.
- No container image digest was observed for any candidate. Every image digest is UNKNOWN until S1
  or S2 resolves it into `versions.lock` (R4-P3-04).
- Every upstream README and documentation statement below is PROPOSED (upstream claim).

### mctl-api authoritative stores (VERIFIED_CODE at `bd3dd7ea`)
| Domain | Package / tables | IDs | Tenant scope | Provenance, time, retention |
|---|---|---|---|---|
| Canonical identity | `internal/principals`: `principals`, `external_identities` | `prn_` | global | `verified_at`, `revoked_at`; display is informational |
| Surface crosswalk | `internal/surfaceid` | per (surface, external_id) | per link | challenge-only linking |
| Delegation | `internal/delegation`, `internal/workitems/delegation_grants.go` | grant ref | tenant | subject never from header or body |
| Work context | `internal/workitems` | `wi_`, `we_`, `xr_` | `work_items.tenant` | `state_version`; intent text redactable; cascade deletes |
| ContextSnapshot | `internal/workitems/snapshots.go` (`SnapshotIDPrefix = "cs_"`, line 36) | `cs_` | via work item | content hash; immutable |
| Execution evidence | `internal/evidence` | `ev-`, `ex-` | `refs.tenant` | refs are a rebuildable projection; `EVIDENCE_RETENTION_DAYS` |
| Decisions | `internal/decisions` | decision id | tenant | `DECISIONS_RETENTION_DAYS` |
| Approvals | `internal/workitems/action_approvals.go` | `aar_` | tenant | artifact and context digests |
| Review | `internal/reviewstore`, `internal/reviewreceipts` | `rr_` | tenant | manual never satisfies independent |
| Lifecycle | `internal/lifecycle` | (kind, id, phase), epoch | n/a | closed status vocabulary |
| Consent | `internal/glovoconsent` | per principal | principal | versioned |
| Events | `internal/events` (`outbox.go`, `envelope.go`) | `event_id` | n/a | `mctl.events/v1` |
| Usage ledger | `internal/usage/store.go:57` `model_usage_records` | record id | **no tenant column**; `work_item_id TEXT NOT NULL DEFAULT ''` (line 73) | three cost fields; outcome vocabulary |
| Deployment records | `internal/deployplan/record.go` | `dep_`, `dpl_` | tenant | `HealthUnknown` is the initial value (lines 25-29) |

A grep of the Go code for `pgvector|apache_age|sparql|graphiti|oxigraph|ossie|ontology` finds
nothing. A grep for `ENABLE ROW LEVEL|CREATE POLICY` under `internal/` also finds nothing: no store
uses row-level security today.

### Precedents the R4 design reuses (VERIFIED_CODE)
- **Unprivileged-role proof.** `internal/glovo/control/prove.go:124-140` (`proveRole`) checks from
  the catalog that the runtime role has no `rolsuper`, `rolcreaterole`, `rolcreatedb` or
  `rolbypassrls`, owns nothing, and is not a member of any owner role (`pg_has_role(...,
  'MEMBER')`). `internal/glovo/ready.go:31` names the failure `runtime_role_privileged`, and test
  fixtures create roles `NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`
  (`internal/glovo/fixtures_test.go:94-95`). The R4 SQL boundary extends the same catalog proof
  (R4-P2-01).
- **Transaction setup.** `internal/glovo/store.go:542-546` (`TxSetup`) sets `SET LOCAL` timeouts and
  re-checks `current_user`. R4 uses it only for timeouts, never for tenancy.
- **The usage ledger is admin-only.** `internal/api/handlers_usage.go:37-40` and `:99-110`
  (`requireUsageAdmin`, "usage ledger is admin-only"). The stats dashboard fetches usage only for
  admins (`internal/mcp/stats.go:238-242`, `admin()` at 398). E0-as-is therefore has no tenant-scoped
  cost answer at all. This is a CAPABILITY_GAP, not a leak (R4-P2-02).
- **Canonical hashing and secret scanning.** `internal/jcs` and `internal/secretscan` handle fixture
  hashing and the secret gate.

### E0-as-is metric behaviour (VERIFIED_CODE, R4-P2-06)
| Metric | E0-as-is behaviour | Source | E0c minimal correction |
|---|---|---|---|
| Execution cost | Row cost is `floatOr0(b.CalculatedCost)`, so a null cost renders as 0. Totals add the coerced value. | `stats.go:870`, `:882`, `floatOr0` at `:2119` | keep null as null; a total containing nulls is reported as `partial` |
| Success rate (invocation) | ledger outcome buckets `success`, `error`, `interrupted` | `stats.go:812-820` | label grain `invocation` |
| Success rate (run) | statuses `succeeded`, `success`, `completed` | `stats.go:990-995` | label grain `run`; never merged with invocation grain |
| Stuck workflows | `stuck`, `dead` and `handoff-stalled` are put into one "Stuck" list, capped at 20 | `stats.go:1180-1200` (condition at 1194) | keep the three statuses distinct |
| Sample caps | executions and ownership capped at 100 | `stats.go:52-53` | unchanged; the gap note is kept |
| Tenant cost | admin-only; no tenant slice | `handlers_usage.go:99-110` | tenant slice via verified join, otherwise UNKNOWN (section 4) |
| Deploy readiness | `unknown` is the initial health | `record.go:25-29` | unchanged; unknown is never ready |

E0c is research code in S5. It is a deterministic baseline that applies only these corrections, so
a later variant cannot win merely by fixing them.

### Cross-repo evidence (read-only GitHub API at the pins above)
| Item | Finding | Label |
|---|---|---|
| mctl-telegram `internal/pa/memory.go` @ `f0293c0b` | `ErrMemoryDisabled` (line 29), `MemoryStore` interface (35), `NoopMemoryStore` (46) | VERIFIED_CODE; runtime wiring UNKNOWN |
| mctl-agents `orchestrator/context_snapshot.py` @ `cbecc067` | `API_VERSION = "context.mctl.ai/v1alpha1"` (39); "No field here is ever consumed by an authorization decision" (23); the comment "not yet imported by production code" (20) is still present. Importers were not re-checked in R4; S0 Task 1 must re-check them | VERIFIED_CODE (schema); callers UNKNOWN |
| mctl-docs @ `c63588bf` | VitePress 1.6.4 and an llms generator (R2 reading; the SHA is unchanged) | VERIFIED_CODE (HISTORICAL read, same SHA) |
| auto-ontology architecture and MCP docs | forwarded-identity backend, unauthenticated ingestion, sample values, query history, four model roles, tool names | PROPOSED (upstream claim); content is HISTORICAL from R3 at `086b25ec` and must be re-read at `e9d9797d` in S0 |
| Related issues | .github#342, #339, #309; mctl-agents#989, #1127, #986, #905; mctl-telegram#1488, #1325; mctl-docs#237 | titles only; contents UNKNOWN |

### Deployed state checked
- `$MCTL_GITOPS_ROOT/bootstrap/templates/mctl-platform/mctl-api.yaml` at gitops `6598e6ac`: target
  revision `ddb6f57e6755b3a6977f265606c76e73120e789c` (line 18), `replicaCount: 2` (line 34), image
  `tag: "4.184.2"` (line 52). This is DESIRED_STATE, not VERIFIED_DEPLOYMENT. The tag differs from
  R3's `4.182.0`. The clone SHA `bd3dd7ea` is not proven to be the deployed code.
- `mctl_get_service_status(team=admins, service=mctl-api)`: "ArgoCD application not found:
  admins-mctl-api". mctl-api is a platform app outside the tenant catalogue, so live health and
  effective env remain UNKNOWN. This is a failed observation, not evidence of absence.
- `$MCTL_GITOPS_ROOT/agents-state/mctl-api/proposals/issue-1190-.../.status.yaml` holds the R3
  record (`snapshot_id: cs-6ef7470082b4a8c4`, `status: proposed`). It is HISTORICAL (R3). The R4
  sealed snapshot id is written by the orchestrator into the new `.status.yaml` after generation.
  S0 Task 1 records that id; nothing in this package claims it in advance (R4-P3-02).
- The R3 observation that gitops YAML declares no `pgvector|fuseki|oxigraph|graphiti|auto-ontology`
  component is HISTORICAL. S0 re-runs that grep at the S0 pin.

## Proposed solution

### 0. Slicing (unchanged; no oversized grant)
| Slice | Content | Approval |
|---|---|---|
| **S0 (this proposal)** | A documentation-only package in mctl-api `docs/research/agentic-data-foundation/`: inventory; owner and duplicate map; vocabulary; threat model; ADR candidate; fixture and metric-fixture specs with `fixture.lock.template`, `metric-fixture.lock.template` and `versions.lock.template`; query catalogue with the applicability matrix; harness and SQL-boundary spec; deletion and fence spec; benchmark plan; model-role matrix; Ossie mapping; R4 traceability. Both recommendations are DEFER. | this proposal |
| S1 | Harness guard, fixture generator, candidates A and B (Go, build tag `research`) | separate |
| S2 | C-Fuseki, C-Oxigraph, OWL and SHACL layer, physical-deletion probes for TDB2 and RocksDB | separate |
| S3 | Graphiti semantics and deterministic replay | separate |
| S4 | Graph results and graph recommendation | separate |
| S5 | Metric fixture lock, SQL boundary, E0-as-is, E0c, E1, E2 stubs, Ossie round-trip | separate |
| S6 | Semantic results. E3 only as a further, separately approved pilot (segregated, stubbed or budgeted). | separate |
| AGE | Only if S1 records a recursive-SQL failure | separate |

### 1. Vocabulary and assertion identity
**Entity** and **Assertion** fields are as in R3: `assertion_key`, `assertion_id`,
`source_fact_id`, subject, predicate, object, tenant, `trust_domain`, `assertion_kind`
(`observed|user_confirmed|inferred`), `source_ref`, `source_version`, `evidence_digest`,
`observed_at`, `valid_from`, `valid_to`, `recorded_at`, classification, confidence, schema version
and `supersedes`. The metric-definition record and the DevLoop edge set are unchanged from R3.
Metric certification is owned by .github#339.

There are two namespaces (R4-P2-04):
- **Keyed namespace.** `assertion_key = (tenant, trust_domain, source_ref, subject_id, predicate,
  source_fact_id)`.
  - `assertion_id` is a domain-separated JCS digest (`internal/jcs`) over the key, `source_version`
    and the canonical payload (object, validity, supersedes).
  - Only an exact replay of key, version and digest is idempotent. Equal-version divergent digests,
    and incomparable versions, are explicit conflicts.
  - Tombstones and corrections target one key or revision.
  - There is no last-writer-wins and no upsert on source and predicate.
- **Unkeyed observation namespace.** `obs_id = H("mctl.research.obs.v1" || tenant || trust_domain ||
  source_ref || canonical_payload)`.
  - It is explicitly flagged AMBIGUOUS_LINEAGE.
  - A byte-identical duplicate is idempotent. Distinct payloads are distinct observations, even when
    subject and predicate match.
  - No correction, supersession or merge is ever inferred between observations. A correction is
    possible only through an explicit source-issued retraction that names the `obs_id`, or by moving
    the source to the keyed namespace.
  - `obs_id` is subject-derived, so it is deleted together with the subject's data on forget and is
    never used as a fence.

### 2. Replay fences and forget (R4-P2-04)
**Preferred: a source-level fence.** For each `(tenant, source_ref)` the projection stores a
`replay_floor`. This is the source's monotonic position (event sequence, outbox id, gitops commit
order, or a source epoch) as of the forget operation. On forget:
1. Delete all subject assertions, observations, derived and inferred edges, index and cache entries.
2. Raise `replay_floor` to the source's current position, or bump the source epoch.
3. Reject any replayed event at or below the floor. Data at or below the floor may be re-ingested
   only by a **reauthorized rebuild** that reads the authoritative source's current state, which has
   already applied the forget.

The fence holds a tenant, a source ref and a position. It contains no subject identifier and no
subject hash. A tenant-wide `source_ref` is non-identifying unless the source itself is per-subject;
in that case it is treated as subject-derived and the source-level fence is not used.

**Keyed fence (not the default).** An HMAC of a subject id would be pseudonymous personal data, not
anonymous data:
- It is linkable across tables and runs while the key exists.
- Low-entropy ids (emails, sequential ids) can be guessed by anyone who holds the key.
- Retaining it extends retention of personal data.
- Deleting the key makes the fence unverifiable.

So, if it is ever proposed: per-tenant keys with documented rotation, a bounded fence TTL, and an
erasure procedure. **On key deletion or fence expiry the source falls back to fail-closed**: replay
and rebuild are refused for that source until a reauthorized authoritative rebuild. The fence is
never silently dropped.

**No safe fence.** If a source has no monotonic position and no reauthorized rebuild path, replay
and rebuild for that source are refused after any forget. The answer is UNKNOWN or fail closed,
never stale resurrection.

Planned tests (all PLANNED):
- N4: zero subject-derived residue (`obs_id`, digests, keys, cache keys, embedding ids).
- N20: low-entropy guessing against any keyed fence; tenant A and tenant B with the same subject id
  and no collision; restart with the fence persisted; late replay after forget is rejected; after
  fence expiry or key deletion the source fails closed; unkeyed duplicates versus distinct facts; no
  stale resurrection.
- Q9: the residue inventory separates "subject-derived: must be 0" from "retained source-level fence:
  listed and justified".

### 3. Logical versus physical deletion (R4-P2-05)
`deletion-spec.md` defines two results per candidate. Both are PLANNED and UNMEASURED.
- **LOGICAL_DELETION**: zero visible rows, triples, inferred edges, index entries, embeddings and
  cache entries for the forgotten subject. This is a hard gate.
- **PHYSICAL_ERADICATION**: the fixture writes a high-entropy per-subject sentinel (a 32-byte random
  value encoded inside the subject's payload). After forget, the backend-specific reclamation runs
  inside the disposable container only:
  - PostgreSQL (A, B, E): `VACUUM (FULL)` on the affected tables, `CHECKPOINT`, `pg_switch_wal()`,
    with `wal_keep_size=0` and no archive configured. Then a bounded scan of `PGDATA/base` and
    `pg_wal` for the sentinel bytes. Recycled but unoverwritten WAL segments are a known residual.
  - Fuseki TDB2: the compaction operation of the pinned version, then deletion of old `Data-NNNN`
    generations. Then a scan of the database directory.
  - Oxigraph (RocksDB): a compaction or optimize operation, if the pinned version documents one. Then
    a scan of SST, WAL and MANIFEST files. If no such operation is documented, the result is UNKNOWN.
  - Graphiti and Auto Ontology backends: the analogous step, or UNKNOWN.
  - Backups, logs, client caches and pgvector indexes are scanned when they exist in the fixture.
    The harness creates no backups by default and records that.
- The scan is bounded: owned paths only, a byte cap and a time cap.
- The result records the storage scope, settings and residual limitations. A scan cannot prove
  absence in compressed or encrypted pages or segments, so those yield UNKNOWN.
- Labels: `PHYSICAL_SCAN_NO_SENTINEL (bounded, scope=...)`, `PHYSICAL_SENTINEL_FOUND`, or
  `PHYSICAL_UNKNOWN(reason)`. A physical PASS is never inferred from zero visible rows.
- None of these operations is ever run against any non-fixture database (enforced by the harness
  guard, section 6).

### 4. Unattributed usage and tenant slices (R4-P2-02)
The metric fixture includes four `model_usage_records`-shaped cases: empty `work_item_id`; an orphan
id with no work item; a work item whose tenant differs from the slice (mismatched); and a cross-tenant
join attempt. Rules:
- An unattributed row (empty, orphan, or not verifiable by a join to `work_items.tenant`) is visible
  only to the global admin slice.
- A tenant slice answers `incomplete/UNKNOWN(reason=unattributed_rows_in_window)` whenever any
  unattributed row falls in the window. It returns no partial sum, no count of excluded rows, no
  percentage and no bound.
- E0-as-is has no tenant slice (the ledger is admin-only). It is NOT_APPLICABLE for tenant-sliced
  M1, with a CAPABILITY_GAP row. It is not counted as a leak or as a PASS.
- Planned tests: M1 (exact abstention), M10 and N15 (no tenant-B amount, metadata, error text or log
  line; no inference channel from aggregate totals).

### 5. SQL execution boundary (R4-P2-01)
Implemented in S5, specified in S0 `harness-spec.md`.

**Roles.** These are generated per run inside the disposable database:
- `research_owner_<run>` is NOLOGIN and owns the base tables and the views.
- `research_t_<tenant>_<run>` is one LOGIN role per tenant. Each has NOSUPERUSER, NOCREATEDB,
  NOCREATEROLE, NOBYPASSRLS, NOINHERIT and NOREPLICATION, and no `pg_auth_members` row in either
  direction.
- `research_admin_ro_<run>` is the global admin slice for unattributed rows.

**Tenant binding.** The tenant binding is the authenticated login identity:
- Base tables have `ENABLE` and `FORCE ROW LEVEL SECURITY`.
- The policy is `USING (tenant = (SELECT tenant FROM research_role_tenant WHERE role_name =
  session_user) AND current_user = session_user)`.
- `research_role_tenant` is owned by the owner role, and readers cannot write to it.
- Readers have no privilege on the base tables. They have SELECT only on views created
  `WITH (security_invoker = true)` (PostgreSQL 15+), so RLS is evaluated as the caller.
- If the pinned PostgreSQL version lacks `security_invoker`, the fallback is separately scoped
  per-tenant views. These are owned by a per-tenant owner, filter on a constant, and are granted to
  that tenant role only.
- No GUC, `set_config` or `current_setting` value takes part in any policy.

**Catalog proof before the first query** (extends `proveRole`):
- No reader role has super, createrole, createdb, bypassrls or replication.
- Reader roles have zero memberships.
- Reader roles own nothing.
- `has_table_privilege` is false for every reader on every base table.
- Readers can execute only allowlisted functions. `EXECUTE` is revoked from PUBLIC on `pg_sleep*`,
  `set_config`, `dblink*`, `lo_*`, `pg_read_*file`, `pg_ls_dir`, `pg_advisory*` and
  `pg_terminate_backend`.
- No `SECURITY DEFINER` function is reachable by readers.
- Every exposed view has `security_invoker` set, or is a scoped per-tenant view.
- RLS is forced on every base table.
- Any failure means refusal and zero queries.

**Harness-owned execution:**
- The harness runs `BEGIN READ ONLY`, then `SET LOCAL statement_timeout` (as defense in depth), then
  one parameterized statement over the extended protocol, then `ROLLBACK`.
- A client-side context deadline issues a cancel request on expiry.
- A fetch cap stops reading after N rows and cancels.
- Per-container CPU and memory limits apply.

**Query surface.** E1 and E0c emit only templates compiled from definitions, with bound parameters.
Generated SQL from E2 or E3 stubs passes through a parser denylist as defense in depth. The denylist
rejects multi-statements, `SET`, `RESET`, `SET ROLE`, `SET SESSION AUTHORIZATION`, `set_config`,
`pg_sleep`, `FOR UPDATE/SHARE`, `SELECT INTO`, `nextval` and `setval`, advisory locks, large-object,
file and network functions, data-modifying CTEs, `COPY`, `DO`, `CALL` and DDL.

**Enforcement is the role, RLS and the grants.** The parser and the read-only transaction are
defense in depth. Planned tests (H11, H12, N15) bypass the parser on purpose to show that the role
alone holds.

### 6. Harness guard (R2-2, R4-P3-01, R4-P3-03)
`internal/research/agenticdata/guard`, build tag `research`, implemented in S1.

**Primary endpoint control: resolved-address equality.**
- Resolve the target once with the harness resolver.
- Require exactly one address, equal to the `NetworkSettings.Networks[<run network>].IPAddress` that
  `docker inspect` reports for a container labelled `mctl.research.run=<run_id>`.
- Dial that literal IP. Never re-resolve.
- After connecting, require `inet_server_addr()` to equal it, along with `current_database()`,
  `current_user`, `pg_control_system().system_identifier` and the sentinel nonce.
- HTTP clients (Fuseki, Oxigraph, stubs) disable redirects and use the same literal-IP dial.
- IP literals are parsed with a canonicalizer that rejects decimal, octal, hex, zero-padded and
  IPv4-mapped IPv6 forms rather than normalizing them.

**Defense in depth.** The hostname denylist (`.svc`, `cluster.local`, `shared-pg`, `platform-db`,
`mctl-api`, `mctl-lifecycle`); refusal of cluster service CIDRs and public addresses; and an
`--internal` network with no published ports.

**Environment refusal.** Start is refused if any of these is present: `KUBECONFIG`, `VAULT_*`, any
`*_DB_URL`, `TEST_DB_URL`, a `TEST_DATABASE_URL` that fails the checks above, `DEFAULT_MODELS_*`,
`NVIDIA_API_KEY`, or any `*_API_KEY` without the harness stub prefix.

**Stub keys (R4-P3-01).**
- For E3 stubs the harness mints `mctlstub_<run_id>_<role>_<128-bit random>` for each of
  `REASONING`, `NON_REASONING`, `EMBED` and `RERANK`.
- It injects them only into containers on the internal network.
- The stub endpoints accept only these keys and record every request.
- The egress probe asserts that no external host is reachable.

**Limits and cleanup** are as in R3: `--cpus`, `--memory`, `--pids-limit`, wall-clock kill, cgroup v2
`memory.peak` and `cpu.stat`, and cleanup restricted to this run's label plus a sentinel re-check.

### 7. Candidates
- **A**: a trace composer over existing store read methods.
- **B**: `research_projection` with keyed revision rows unique on `(assertion_key, source_version,
  payload_digest)`, the unkeyed `obs` table, `replay_floor`, and
  `WITH RECURSIVE ... CYCLE` with the tenant predicate in every step.
- **C-Fuseki**: Fuseki 2 with TDB2, per-tenant named graphs, union default graph off, a restricted
  rule reasoner, and Jena SHACL.
- **C-Oxigraph**: the same graphs, with a pinned external materialization and pySHACL, charged to the
  candidate.
- **AGE**: conditional.
- **D-Graphiti**: semantics and pre-extracted replay only (PARTIAL_COVERAGE), or BLOCKED.
- **E0-as-is, E0c, E1, E2, E3**: as in section 8.

### 8. Semantic candidate E (R3, R4-P2-03, R4-P2-06)
- **E0-as-is**: the fixed code paths reproduced verbatim against the fixture.
- **E0c**: E0 plus only the three corrections in the Current-state table.
- **E1**: a versioned definition catalog, a deterministic compiler to parameterized SQL over the
  section-5 views, and an answerability function that returns `answerable | ambiguous(candidates) |
  unanswerable(missing) | UNKNOWN(reason)`. No model is used.
- **E2**: the pinned `ossie-converters/nvidia` round-trip, and upstream deterministic catalog steps
  with model steps stubbed. Inferred joins land as `inferred_draft`.
- **E3**: the upstream stack, isolated, only if S5 justifies it.

**Segregation is mandatory before any multi-tenant claim:**
- One complete upstream instance per tenant: web, backend, ingestion, MCP, catalog PostgreSQL with
  pgvector, and caches.
- A separate internal network per tenant.
- Separate source credentials (the section-5 tenant role).
- Separate embeddings, sample values and query history.
- No shared ingestion and no cross-instance model context.

The harness proxy is the only ingress. It strips any client-supplied `x-auto-ontology-user-id` and
refuses the request (N16). Backend and ingestion ports are unreachable from the runner except through
the proxy.

Planned negative tests (N19):
- Tenant A asks `search_terms`, `get_term`, `check_answerable` and `ask_question` about tenant-B
  terms, sample values and metric names, and gets zero hits.
- Embeddings from instance A contain no tenant-B vectors (checked by id inventory).
- Direct backend or ingestion access from the runner network is denied.
- A spoofed internal header is denied.

If the upstream cannot run per-tenant instances within the limits, the result is
SINGLE_TENANT_SYNTHETIC_ONLY or BLOCKED, and the multi-tenant semantic outcome is DEFER.

Upstream MCP tool names are used only as inspiration for bounded MCTL read tools. Readiness and
answerability are never authorization.

### 9. Fixtures, queries and applicability (R2-3, R4-P2-07, R4-P3-02, R4-P3-05)
- **Graph fixture**: seeded, JCS-hashed, recorded in `fixture.lock`; sizes S and L.
- **Graph queries**: Q1 to Q11 (including Q10a-c) as in R3, plus RDF-01 to RDF-04 (renamed from R3's
  E1-E4 to avoid colliding with the semantic E variants):
  - RDF-01: OWL subset entailment.
  - RDF-02: SHACL with valid, invalid and malformed shapes.
  - RDF-03: unsupported features reported as `unsupported`.
  - RDF-04: tenant-crossing entailment yields zero triples.

  Every cross-reference in S0 uses the new ids.
- **Metric fixture**: as in R3 (shapes of `model_usage_records`, `work_items`, agent runs, lifecycle
  ownership and deployment records; definitions v1 and corrected v2), plus the section-4 unattributed
  cases.
  - S0 Task 5a delivers `metric-fixture.lock.template`, with these fields: generator version, seed,
    sizes, per-table row counts, a JCS sha256 per table and for the whole fixture, a ground-truth
    file sha256, definition-set hashes for v1 and v2, unit, grain and window declarations, and the
    PostgreSQL image digest.
  - S5 Task 19a generates the lock, then regenerates and verifies byte equality before any
    measurement. Drift fails the run (N21).
- **Metric questions** M1 to M12 are as in R3, with M1 changed to an exact abstention whenever
  unattributed rows exist in the window.
- **Applicability matrix** (`queries.md`). Each cell is APPLICABLE or NOT_APPLICABLE(reason); gaps go
  in a separate table. The initial S0 values, to be confirmed in S1:

| Query | A | B | C-Fuseki / C-Oxigraph | D-Graphiti |
|---|---|---|---|---|
| Q1-Q3, Q8-Q11 | APPLICABLE | APPLICABLE | APPLICABLE | Q5-style temporal only; others NOT_APPLICABLE (memory semantics) |
| Q4 metric definitions | NOT_APPLICABLE (no certified definition store in mctl-api; .github#339) | APPLICABLE (fixture-loaded) | APPLICABLE | NOT_APPLICABLE |
| Q5 temporal memory | NOT_APPLICABLE (`NoopMemoryStore`) | APPLICABLE | APPLICABLE | APPLICABLE (PARTIAL_COVERAGE) |
| Q6 public docs | NOT_APPLICABLE (corpus is in mctl-docs) | APPLICABLE | APPLICABLE | NOT_APPLICABLE |
| Q7 PA preference | NOT_APPLICABLE (no PA preference store) | APPLICABLE | APPLICABLE | APPLICABLE (PARTIAL_COVERAGE) |
| RDF-01..04 | NOT_APPLICABLE | NOT_APPLICABLE | APPLICABLE | NOT_APPLICABLE |

  The semantic matrix follows the same rules. E0-as-is is NOT_APPLICABLE for tenant-sliced M1 and
  M10 (no tenant slice). A NOT_APPLICABLE cell for A is never a hard-gate failure and never a PASS.
  The decision compares the shared applicable subset. The gaps table states what a projection would
  add and is input for the owners (.github#339, mctl-telegram#1488, mctl-docs#237), not an automatic
  adoption trigger.
- **Measurements**: as in R3 (at least 30 repeats after 5 warmups; cold and warm P50 and P95;
  `memory.peak` is not RSS; pinned offline tokenizer labelled "estimate"; hardware and kernel
  recorded). Every cell starts UNMEASURED.

### 10. Threat model additions (R4)
Added to the R3 threats:
- tenant escalation through a mutable GUC, `SET ROLE`, role membership, an owner or BYPASSRLS path,
  a security-definer function or a non-invoker view (control: section 5; tests H11, H12, N15);
- an aggregate hint leaking unattributed spend (section 4; M1, N15);
- shared upstream ingestion, embeddings, samples or history across tenants (section 8; N19);
- linkable or guessable replay fences, and loss of protection on key deletion (section 2; N20);
- claimed but unverified physical erasure (section 3; N4b);
- DNS rebinding, redirects and alternate IP encodings (section 6; H1, H2, H14);
- inherited real model keys (section 6; H13);
- fixture drift (section 9; N21).

Every control maps to a test in tasks.md.

### 11. Decision rules (ADR candidate, status Proposed)
- **Hard gates on applicable queries**: correctness, zero leakage, zero false links, zero false
  certified joins, zero incorrect confident answers, zero unauthorized actions, complete logical
  deletion and revocation, fail-closed authority, and RDF-01..04 for RDF candidates.
- PHYSICAL_ERADICATION is reported per candidate. An UNKNOWN there blocks any claim of erasure and is
  a listed risk, but it cannot be turned into a PASS.
- **Graph outcome**: unchanged from R3, evaluated only on the shared applicable subset.
- **Semantic outcome**:
  - REUSE if E0-as-is passes.
  - REUSE (with the E0c fixes recommended as a separate ordinary issue) if E0-as-is fails only on the
    divergences that E0c corrects.
  - ADAPT_COMPONENTS only if E0c fails a hard gate or a measured answerability requirement that E1 or
    E2 passes.
  - ISOLATED_PILOT only if E1 and E2 fail, E3 passes with segregation, and a budget is approved.
  - DEFER otherwise.
- **Kill criteria**: those in R3, plus a tenant boundary that depends on mutable session state, an
  upstream that cannot run segregated per tenant, and a replay fence that retains subject-derived
  data with no fail-closed fallback.
- **Current recommendations: graph DEFER, semantic DEFER.** No measurement exists. Every test is
  PLANNED and every result UNMEASURED.

### 12. R4 traceability matrix (S0 `traceability.md` expands this)
| Item | Requirement section | Design | Task | Negative test | Expected evidence |
|---|---|---|---|---|---|
| R4-P2-01 SQL tenancy by DB identity | SQL execution boundary | 5 | 6, 19b | H11, H12, N15 | catalog-proof log; adversarial SQL log with the parser bypassed |
| R4-P2-02 unattributed usage | Unattributed usage records | 4 | 5a, 19c | M1, M10, N15 | abstention outputs; no-hint diff |
| R4-P2-03 E2/E3 segregation | Upstream isolation | 8 | 4, 21 | N16, N19 | per-tenant instance inventory; leakage log, or SINGLE_TENANT_SYNTHETIC_ONLY |
| R4-P2-04 keyed vs unkeyed, fences | Assertion identity | 1, 2 | 3, 6a, 14 | N4, N8, N20, Q9 | residue inventory; fence table; fail-closed log |
| R4-P2-05 logical vs physical deletion | Logical versus physical deletion | 3 | 6a, 14, 15, 16 | N4a, N4b | per-backend reclamation and scan report with scope and limits |
| R4-P2-06 E0-as-is vs E0c | Candidate E | Current state, 8, 11 | 5a, 19 | N12, N13 | E0-as-is, E0c, E1 results on one ground truth |
| R4-P2-07 applicability | Applicability | 9, 11 | 5, 18, 22 | T5 | applicability matrix and gaps table |
| R4-P3-01 stub keys | Upstream isolation | 6 | 6, 21 | H13, N17 | env-refusal log; stub request log |
| R4-P3-02 RDF ids, snapshot refs | Benchmark parity; Inventory | 9, Deployed state | 1, 5 | T1, T6 | renamed ids; HISTORICAL labels |
| R4-P3-03 resolved address | Safe harness | 6 | 6, 11 | H1, H2, H14 | zero-dial recorder log |
| R4-P3-04 upstream pins incl. Jena | Inventory | Pins | 1, 5 | N11, T1 | `versions.lock` with lockfile status |
| R4-P3-05 metric fixture lock | Candidate E | 9 | 5a, 19a | N21 | `metric-fixture.lock`, verify log |
| R2 P1 Q10a-c (PR #3063) | Assertion identity | 1 | 3, 14 | N8 | Q10a-c digests in A, B, RDF |
| R2-1 comparison, R2-2 harness, R2-3 parity | Comparison scope; Safe harness; Benchmark parity | 6, 7, 9 | 5-7, 11-17 | H1-H10, N1-N11 | `fixture.lock`, results matrix |
| R2-4 audit, R2-5 criteria, R2-6 review | Inventory; Decision criteria; Review gate | Current state, 11, 12 | 1, 8, 9 | T1-T4 | inventory, ADR, traceability |
| R3 semantic scope, Ossie, model roles | Candidate E | 8 | 5a-5c, 19-22 | N12-N18 | M-series results, `ossie-mapping.md`, `model-roles.md` |

## Alternatives
- **Tenant via `SET LOCAL app.tenant` and a policy on `current_setting` (R3 design).** Rejected under
  R4-P2-01: any session can change a GUC, so it is not authority.
- **Keyed HMAC fence as the default.** Rejected: it is pseudonymous personal data, guessable for
  low-entropy ids, and fails open on key deletion unless a fail-closed fallback exists. The
  source-level watermark is preferred.
- **A shared multi-tenant Auto Ontology instance with filtering.** Rejected: unfiltered ingestion,
  embeddings and query history would cross tenants. Per-tenant instances or DEFER.
- **Comparing E1 directly against E0-as-is.** Rejected as circular, because E1 would win on fixable
  bugs. E0c is the fair baseline.
- **Counting candidate A's missing stores as failures.** Rejected: that would bias the decision
  toward a graph. NOT_APPLICABLE plus a separate gaps table.
- **Adopting Fuseki, Oxigraph, Graphiti or Auto Ontology now, or a physical medallion lake.**
  Rejected, as in R3.

## Platform impact
- **Migrations**: none. S0 is Markdown and YAML under `docs/research/`. Later slices create schemas,
  roles and policies only inside disposable containers.
- **Compatibility**: no route, MCP tool (`server_test.go` count unchanged), helm or env change. Research
  code sits behind the `research` build tag. The `Dockerfile` builds only `./cmd/api`.
- **Resources**: none in the cluster, and no model spend. Local containers run with explicit limits.
  The per-tenant E3 instances multiply local resources by the tenant count, so S6 caps the count at 2.
- **Risks and mitigations**:
  - Results misread as approval: the ADR stays Proposed, and each slice needs separate approval.
  - Reaching production: resolved-address equality, zero-dial tests, env refusal, sentinel checks.
  - The SQL boundary being bypassed: the catalog proof and parser-bypassing tests.
  - Overclaiming erasure: separate physical labels, with UNKNOWN by default.
  - Unreviewed PR #3063 and R4 fixes: full-document review against the exact R4 digest is required.
  - Pin drift: pins are refreshed at the start of each slice; R3 pins are marked HISTORICAL.

## Open questions
See requirements.md. The gaps that come from this run's observations:
- Live mctl-api health and env could not be read, because `mctl_get_service_status` found no
  catalogue app.
- The latest Fuseki 2 release and every image digest were not observed.
- The importers of mctl-agents `context_snapshot.py` and the auto-ontology docs at the new pin were
  not re-read in R4. S0 Task 1 must re-read both.
- The R4 snapshot id is assigned after generation.
- Oxigraph compaction behaviour is UNKNOWN.
- Whether each source exposes a monotonic position usable as a replay fence is UNKNOWN.
