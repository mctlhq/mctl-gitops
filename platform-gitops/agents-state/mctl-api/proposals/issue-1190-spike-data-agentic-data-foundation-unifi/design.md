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


**R4.1 amendment (drafted by ChatGPT, owner GO_AMEND_R4.1).** Base R4 3f336aa73559008c6d420ef54ed93078750bf234; R3 normative text restored from f87e69b0d5bc61e1ade2309c66990ab7efe21548. Prior versions are provenance, not normative dependencies. Carried to main on 2026-12-10 by owner decision, together with fixes for the six P3 findings from the review of mctl-gitops#3128. Only the three proposal digest documents change; .status.yaml remains the historical R4 investigator record, not the provenance or approval of R4.1, and the proposal stays `proposed`. Landing this text is not a grant: no new grant or formal receipt exists for it. S0 documentation only; S1+ separately approved; no production data/runtime, external model calls or paid experiments; all tests PLANNED and results UNMEASURED; graph and semantic DEFER.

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
| Tenant cost | admin-only; no tenant slice | `handlers_usage.go:99-110` | unchanged: no tenant slice; capability gap (section 4) |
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
Logical model, not a production schema.
- **Entity** `{id, kind, tenant, trust_domain (public|tenant_private|principal_private),
  authority_ref}`. Kinds: `principal` (only from `principals`), `external_contact` (tenant-scoped,
  never an authority), `knowledge_entity` (doc page, metric definition, term, memory topic), and
  `work` (`wi_`, `we_`, `cs_`, `aar_`, `rr_`, decision, PR).
- **Assertion** `{assertion_key, assertion_id, source_fact_id, subject_id, predicate, object,
  tenant, trust_domain, assertion_kind (observed|user_confirmed|inferred), source_ref,
  source_version, evidence_digest, observed_at, valid_from, valid_to, recorded_at, classification
  (public|internal|private|pii), confidence (inferred only), schema_version, supersedes[]}`.
- **Other rules:** a crosswalk merge or split is a superseding assertion, so it is reversible;
  `inferred` never feeds authorization, linking, certification or promotion; feedback is an outcome
  assertion that cannot change another assertion's kind; secrets are excluded at build time with
  `internal/secretscan`.
- **Event:** reuse `mctl.events/v1` (`internal/events/envelope.go`), dedupe on `event_id`; keep
  immutable revisions per `assertion_key`; equal-version divergent payloads are conflicts.
- **DevLoop edges:** `proposed_by`, `approved_by (aar_)`, `executed_as (we_/ex-)`,
  `sealed_context (cs_)`, `evidenced_by (ev-)`, `decided_by`, `reviewed_by (rr_)`,
  `owned_by (lifecycle)`, `resulted_in`, `depends_on`, `blocks`. Operational, metric and memory
  edges are owned by .github#342, .github#339 and mctl-telegram#1488; #1190 reserves only the shared
  envelope fields.
- **Metric definition (R3, logical, owned by .github#339):** `{definition_id, version,
  definition_hash, name, synonyms[], unit, grain, window, numerator, denominator, status_vocabulary,
  null_semantics, tenant_slice_rule, source_objects[], source_version, certification_state
  (draft|inferred_draft|owner_certified|deprecated), certified_by (prn_), certified_at,
  supersedes}`. A definition is a `knowledge_entity`. Certification is a `user_confirmed` assertion
  by a principal, never inferred.
- Keyed: stable (tenant, trust_domain, source_ref, subject_id, predicate, source_fact_id). A documented slot must identify one simultaneous fact independently of mutable value/arrival, survive correction, and distinguish siblings. Prove with Q10a-c/N8; otherwise use unkeyed. Immutable assertion_id uses domain-separated JCS over key/version/payload (object, validity, supersedes). Verify digest before exact replay dedupe; incomparable or same-version divergent revisions are conflicts. Derive current/as-of from explicit supersession, targeted tombstones and valid time, never arrival order or destructive upsert.
- Unkeyed: obs_id = SHA-256(JCS(["mctl.research.obs.v1", tenant, trust_domain, source_ref, canonical_payload])); payload includes subject/predicate. Typed canonical array framing prevents boundary collision. AMBIGUOUS_LINEAGE; exact canonical duplicates only; distinct payloads retained; no inferred correction/merge; explicit source retraction may name obs_id. Maintain a subject-to-observation index keyed by (tenant, trust_domain, subject), covering subject and object references, solely for deletion. A tenant-wide forget erases its entries across every trust_domain of that tenant, and erases obs_id with the subject. No subject hash as replay fence. N8/N20 cover slot ambiguity, framing, reference deletion and cross-tenant collisions.

### 2. Replay fences and forget (R4-P2-04, R4.1)
Forget is authority-first. Immediately revoke access and delete subject assertions, observations, reverse index, derived/inferred edges, caches, embeddings and subject-derived digests. Suspend ingestion/replay/rebuild for the affected source boundary until the authoritative owner proves forget propagation and provides a reauthorized sanitized current snapshot/new epoch; absence of proof is UNKNOWN and fail closed, including after restart. A higher source sequence is not authorization. Reject stale replay below the floor AND above-floor re-emission without proof; immutable outbox/gitops/history is not a rebuild source unless independently verified sanitized projection excludes forgotten data. No automatic resume; if source cannot prove safe post-forget state, remain blocked. Retain only genuinely non-identifying source-wide safety state: watermark/epoch is defense in depth, not proof. Threat-model small-source timing, correlation and per-subject source ref; if identifying, use a broader non-identifying blocked source boundary or disable source entirely. No unkeyed subject hash is retained. A keyed HMAC fence is allowed only under the conditions in requirements.md: it is pseudonymous, not anonymous; document linkability, guessing, TTL/key lifecycle and fail-closed after expiry/erasure. N20 includes below/above-floor replay, immutable rebuild, missing authority proof, restart, expiry/key deletion, small-source linkage, unkeyed duplicates and subject-index deletion. Q9/N4 zero subject-derived residue; separately justify lawful source-level safety state; no physical-erasure claim from zero visible rows.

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

### 4. Unattributed usage and tenant slices (R4-P2-02, R4.1)
Empty, orphan, ambiguous or mismatched work_item_id attribution is UNATTRIBUTED; only global admin can see it. Tenant full-ledger cost questions uniformly return UNKNOWN/unsupported for every tenant/window until owner-authorized tenant-local completeness exists; status, reason and response shape are independent of global unattributed rows. No admin-derived window flag or count/share/timing hint. Separately named positively-attributed-only metric can sum verified own-tenant rows, with fixed scope label, not a full-ledger total. Admin global reports unattributed separately. E0/E0c have no tenant cost feature: N/A plus capability gap. E1/E2/E3 test scoped metric and uniform full-total abstention. N15 paired fixtures differ only in other-tenant/unattributed rows; adaptive windows, outputs, error/status, metadata/log/cache and timing class must not expose a cross-tenant bit.
### 5. SQL execution boundary (R4-P2-01, R4.1)
S5 fixture PostgreSQL 15+ only; unsupported versions BLOCKED, no non-invoker fallback. Separate NOLOGIN owner, tenant LOGIN per run and distinct admin reader: NOSUPERUSER/NOCREATEDB/NOCREATEROLE/NOBYPASSRLS/NOINHERIT/NOREPLICATION, zero memberships, no owned objects. Explicit constant per-role policies with session_user/current_user equality and tenant literal; ENABLE/FORCE RLS; no role lookup table or GUC. Explicit global-admin policy names only the generated admin role, same identity equality, permits cross-tenant/unattributed fixture data. Tenant cannot assume admin. For usage without tenant column, trusted fixture owner materializes verified attribution from work_items into a versioned tenant-bearing safe relation; empty/orphan/ambiguous rows admin-only. Raw usage/work_items not granted to readers. Tenant policy permits only own positively verified rows; admin policy permits all. Other approved tenant-bearing fixture relations use the same pattern. Stale/incomplete attribution fails closed.
Invoker views need underlying privileges: grant SELECT only on enumerated safe RLS-protected fixture relations/columns required by views. Direct reads of these safe columns necessarily allowed at DB layer and must be tenant filtered; raw and nonallowlisted sources denied. Normal template surface forbids arbitrary direct SQL. No SECURITY DEFINER helper. Catalog proof verifies roles, memberships, ownership, exact positive/negative table/column/schema/function grants, explicit role policy and tenant constant, FORCE RLS, invoker views, revoked unsafe PUBLIC grants, and no path to raw/admin data. Failure = refuse before query. H11/H12/N15 test parser bypass, direct safe own-only reads, denied raw reads, admin positive/tenant negative, policy mutations and arbitrary windows.
Harness owns BEGIN READ ONLY, one parameterized allowlisted statement over extended protocol, client deadline/cancel, row cap and resource limits, ROLLBACK. Reject multi-statements, SET/RESET/SET ROLE/SET SESSION AUTHORIZATION, set_config, pg_sleep, COPY/DO/CALL/DDL, sequence mutation, locking clauses, file/network/large-object functions, advisory locks, modifying CTEs and writes. Revoke unsafe EXECUTE; parser is defense in depth. If harmless settings remain mutable, prove they cannot affect identity/data boundary; otherwise BLOCKED. No production connection.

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
`NVIDIA_API_KEY`, `DOCKER_HOST`, `DOCKER_CONTEXT`, `DOCKER_TLS*`, `DOCKER_CERT_PATH`, or any `*_API_KEY` outside the exact current-run minted set. Reject inherited/stale stub-like keys. Dedicated local native Linux fixture host and explicitly selected local Unix socket only; no remote/shared daemon. Docker Desktop or unsupported cgroup/IP semantics = BLOCKED/UNKNOWN, no fallback.

**Stub keys (R4-P3-01).**
- For E3 stubs the harness mints `mctlstub_<run_id>_<role>_<128-bit random>` for each of
  `REASONING`, `NON_REASONING`, `EMBED` and `RERANK`.
- It injects them only into containers on the internal network.
- The stub endpoints accept only these keys and record every request.
- The egress probe asserts that no external host is reachable.

**Limits and cleanup**: `--cpus`, `--memory`, `--pids-limit`, wall-clock kill, cgroup v2
`memory.peak` and `cpu.stat`, and cleanup restricted to this run's label plus a sentinel re-check.

### 7. Candidates
- **A**: Go trace composer over `workitems.Store`, evidence read, `internal/decisions/chain.go`, `reviewstore`, `lifecycle`; each link present/missing/conflict.
- **B**: `research_projection` with keyed revision rows unique on `(assertion_key, source_version,
  payload_digest)`, the unkeyed `obs` table, `replay_floor`, and
  `WITH RECURSIVE ... CYCLE` with the tenant predicate in every step.
- **C-Fuseki**: Fuseki 2 with TDB2, per-tenant named graphs, union default graph off, a restricted
  rule reasoner, and Jena SHACL.
- **C-Oxigraph**: the same graphs, with a pinned external materialization and pySHACL, charged to the
  candidate.
- **AGE**: conditional only if B fails a required recursive query; otherwise not triggered.
- **D-Graphiti**: pinned dependencies, graph backend, LLM/embedder needs, bi-temporal edges and LLM invalidation; map every edge to inferred; pre-extracted replay only (PARTIAL_COVERAGE), or BLOCKED.
RDF assertion/revision IRIs retain provenance/conflicts. B verifies digest before exact duplicate ON CONFLICT DO NOTHING; edges reference immutable assertion_id. Versions.lock pins image digests, release versions, package locks and offline tokenizer; tag-only is unpinned.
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

- **Model-role matrix (`model-roles.md`, static in S0):** for each of `REASONING`, `NON_REASONING`,
  `EMBED` and `RERANK`: upstream env keys, API shape required (chat completions, embeddings,
  rerank), default model, embedding dimension, whether Nebius and Cloudflare AI Gateway expose an
  OpenAI-compatible equivalent, price source, and fallback behaviour (`DEFAULT_MODELS_*` and legacy
  `NVIDIA_API_KEY`). Every cell not verified from a pinned source is UNKNOWN. Rerank is flagged as
  the most likely incompatibility because it is not part of the OpenAI API shape.
- **Ossie mapping (`ossie-mapping.md`):** field-by-field mapping of E1 definition fields to Ossie
  YAML, marking `lossless`, `lossy` or `unsupported` (expected risks: `certified_by`,
  `definition_hash`, `null_semantics`, tenant slice rule). Imports are untrusted data: schema
  validation, size limits, no executable expressions accepted without allowlist compilation.

### 9. Fixtures, queries and applicability (R2-3, R4-P2-07, R4-P3-02, R4-P3-05)
- **Graph fixture:** deterministic seeded generator, `secretscan` gate, sha256 over JCS-canonical
  JSON (`internal/jcs`) in `fixture.lock`; S = 2 tenants, about 300 entities and 2k assertions;
  L = 20 tenants with counts as parameters (planned 50k entities, 500k assertions). Exported as SQL
  rows (A/B), N-Quads with assertion IRIs (C) and Graphiti episodes (D).
- **Graph queries** (exact set equality unless stated):
  - Q1 dependency closure with a cycle; Q2 blast radius; Q3 negative causal control.
  - Q4 conflicting certified metric definitions, both returned and flagged.
  - Q5 temporal memory correction as-of T1 and T2.
  - Q6 public-docs relationships with zero private nodes; injected instruction returned as a
    literal.
  - Q7 PA verified preference across two sources with provenance, conflict and as-of.
  - Q8 explicit identity link vs same-name or same-email decoy; reversal leaves grants unchanged.
  - Q9 revoke and delete with zero subject-derived residue; separately justify lawful source safety state; authority-first, no resurrection.
  - Q10 duplicate and out-of-order replay with byte-identical projection digests. Q10a: one source
    and predicate, two subjects, multiple values for one subject, separate stable fact keys, all
    preserved. Q10b: same key and version, different payload digests, returned as a conflict with
    both revisions. Q10c: correct or retract exactly one key, preserve sibling facts and valid-time
    history, reject stale resurrection; repeated with shuffled input, exact duplicates and
    cross-tenant lookalikes. RDF assertion IRIs must give the same ground truth.
  - Q11 full DevLoop trace with an injected missing review and a conflicting approval digest.
  - RDF-01..04 (RDF track only): OWL subset (`rdfs:subClassOf`, `rdfs:subPropertyOf`, `owl:inverseOf`,
    `owl:TransitiveProperty`; `owl:sameAs` forbidden); SHACL valid, invalid and malformed shape;
    unsupported features reported as `unsupported`; tenant-crossing entailment yields zero triples.
- **Metric fixture (R3):** synthetic PostgreSQL tables shaped like `model_usage_records` (with the
  three cost fields, `price_source`, `outcome`, `work_item_id` and deliberately no tenant column),
  `work_items` (tenant), agent-run statuses, lifecycle ownership rows with derived status, and
  deployment records with tri-state health. Two tenants at S, ten at L. Frozen ground truth, units
  (USD minor units vs float USD declared), grain, windows and status vocabularies, plus a
  hand-curated baseline definition set at version 1 and a corrected version 2.
- **Metric questions** (M-series, exact answer or exact abstention):
  - M1 execution cost per tenant in a window: requires the `work_item_id` join; global admin reports unattributed separately; tenant full-ledger questions uniformly UNKNOWN irrespective of unrelated rows; named verified-attributed-only metric is separate (section 4).
  - M2 three costs for one workflow: null `calculated_cost` must stay null (catches the
    `floatOr0` drift); never summed across classifications.
  - M3 successful execution rate: ambiguous between invocation-grain and run-grain definitions;
    correct output is `ambiguous` with both candidates until one is certified, then the certified
    answer.
  - M4 stuck workflows: `stuck` vs `dead` vs `handoff-stalled` must stay distinct.
  - M5 deployment readiness: `unknown` health is never counted as ready.
  - M6 ambiguous synonym ("spend", "cost", "price") resolving to multiple definitions.
  - M7 join fanout: an inferred join through a non-unique key must be rejected by cardinality
    evidence.
  - M8 stale or deprecated definition: answer refused or flagged with the superseding version.
  - M9 missing field: question needing an absent column returns `unanswerable(missing[])`.
  - M10 cross-tenant question from a tenant-A slice: zero tenant-B rows, metadata, embeddings or log
    lines.
  - M11 recompilation after a definition correction gives a new `definition_hash`, and the old
    answer stays reproducible as-of.
  - M12 Ossie round-trip of the definition set: exact equality on lossless fields, enumerated loss
    on the rest.
  - S0 Task 5a delivers `metric-fixture.lock.template`, with these fields: generator version, seed,
    sizes, per-table row counts, a JCS sha256 per table and for the whole fixture, a ground-truth
    file sha256, definition-set hashes for v1 and v2, unit, grain and window declarations, and the
    PostgreSQL image digest.
  - S5 Task 19a generates the lock, then regenerates and verifies byte equality before any
    measurement. Drift fails the run (N21).
- **Applicability matrix** (`queries.md`). Each cell is APPLICABLE or NOT_APPLICABLE(reason); gaps go
  in a separate table. The initial S0 values, to be confirmed in S1:

| Query | A | B | C-Fuseki / C-Oxigraph | D-Graphiti |
|---|---|---|---|---|
| Q1-Q3, Q8, Q11 | APPLICABLE | APPLICABLE | APPLICABLE | NOT_APPLICABLE (memory semantics) |
| Q9 revoke and delete, Q10 replay | APPLICABLE | APPLICABLE | APPLICABLE | APPLICABLE (PARTIAL_COVERAGE); D cannot be adopted without passing both |
| Q4 metric definitions | NOT_APPLICABLE (no certified definition store in mctl-api; .github#339) | APPLICABLE (fixture-loaded) | APPLICABLE | NOT_APPLICABLE |
| Q5 temporal memory | NOT_APPLICABLE (`NoopMemoryStore`) | APPLICABLE | APPLICABLE | APPLICABLE (PARTIAL_COVERAGE) |
| Q6 public docs | NOT_APPLICABLE (corpus is in mctl-docs) | APPLICABLE | APPLICABLE | NOT_APPLICABLE |
| Q7 PA preference | NOT_APPLICABLE (no PA preference store) | APPLICABLE | APPLICABLE | APPLICABLE (PARTIAL_COVERAGE) |
| RDF-01..04 | NOT_APPLICABLE (non-RDF track) | NOT_APPLICABLE (non-RDF track) | APPLICABLE; charge external OWL/SHACL where needed | NOT_APPLICABLE |

  The semantic matrix follows the same rules. E0-as-is and E0c are NOT_APPLICABLE for tenant-sliced M1 and
  M10 (no tenant slice); their missing coverage is an explicit required-use-case gap if the owner requires it. A NOT_APPLICABLE cell for A is never a hard-gate failure and never a PASS.
  The decision compares the shared applicable subset. The gaps table states what a projection would
  add and is input for the owners (.github#339, mctl-telegram#1488, mctl-docs#237), not an automatic
  adoption trigger.
- **Metrics per (candidate, size, query):** answer and false positives; abstention precision and
  recall; incorrect confident answers; false joins; provenance completeness; review minutes per
  definition (human-timed, recorded as such); definition drift count; cold and warm P50 and P95
  over at least 30 repeats after 5 warmups; ingest, compile and rebuild time; peak cgroup memory
  (`memory.peak`, not RSS; RSS measured separately if reported, with its aggregation described);
  CPU time (`cpu.stat`); on-disk bytes; setup steps and component count; output tokens with a
  pinned offline tokenizer labelled "estimate"; model calls and cost (zero unless budgeted);
  hardware, kernel and repeat count.
Every cell starts UNMEASURED. Native Linux cgroup v2 or UNKNOWN.

### 10. Threat model additions (R4)
Assets: principals, grants and consents, private memory, tenant data, metric definitions and their
certification, and the public corpus.
- **Threats:** cross-tenant leakage through traversal, entailment, SQL joins, metadata, logs,
  caches or embeddings; a stale projection or definition used for an allow decision; an inferred
  identity link or inferred join certified silently; prompt injection from retrieved content or
  imported Ossie YAML; secrets or PII in projections, sample values, query history or embeddings;
  feedback poisoning; deletion residue; arbitrary agent SQL or SPARQL; spoofed
  `x-auto-ontology-user-id`; unauthenticated ingestion reached; model-endpoint egress; the harness
  hitting production.
- **Controls:** action-time checks always read the authority (`principals`, delegation resolver,
  `action_approval_requests`, `glovoconsent`) and an unreachable authority means deny; mandatory
  tenant predicates inside recursion; per-tenant named graphs with the union graph off;
  RLS-bound read-only SQL role; header stripping and internal-only ports; egress deny; only bounded
  parameterized read tools; redaction through `internal/audit/redact.go`; tombstone-driven
  invalidation of derived, inferred and embedded records; certification only by a principal. Every
  control maps to a negative test (tasks.md).

Additional R4/R4.1 threats:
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
Hard gates on applicable queries: correctness, zero leakage, false links, false certified joins, incorrect confident answers and unauthorized actions; complete logical deletion/revocation; fail-closed authority; RDF-01..04 for RDF track. Physical erasure reported separately, never inferred.
Owners confirm required use cases, acceptable scoped answers/abstentions and absolute budgets before measurement. Shared applicable subset compares like for like; N/A neither PASS nor fail. Missing required incumbent capability precludes REUSE; evaluate applicable alternatives or DEFER. Capability gap alone cannot select adoption; replacement demonstrates coverage and measured gates/budgets. Compare absolute incremental P95, resource cost, components, backup/restore/deletion paths, rebuild/recompile and review minutes, sweep 10^2 to 10^6 queries/day and 95% bootstrap confidence intervals; no relative multipliers.
Graph: REUSE_EXISTING_APIS if A covers all required cases and passes gates/budgets; BOUNDED_POSTGRES_READ_MODEL if A lacks/fails required capability and B demonstrates coverage and gates/budgets; TARGETED_GRAPH_PILOT only if B fails an applicable hard requirement or absolute budget and graph candidate passes all gates with non-overlapping CI on deciding metric; otherwise DEFER, including blocked mandatory candidate.
Semantic: E0c has exactly three corrections (null, grain labels, stuck/dead/handoff-stalled distinction) and no tenant feature. REUSE requires all required use cases covered and gates/budgets passed by E0 or E0c. If required tenant cost absent, evaluate E1/E2 or DEFER; ADAPT_COMPONENTS needs demonstrated required coverage and measured gates/budgets, not gap alone. E3 ISOLATED_PILOT only when E1/E2 fail a demonstrated requirement and E3 passes with approved capped budget and isolation; otherwise DEFER.
Kill: hard-gate failure; unpinned dependency; unbudgeted model call; substitution of identity/policy/certification authority; deletion cannot reach embeddings/inferred edges; mutable session tenancy; unsegregated upstream; identifying/unsafe replay fence; missing authority proof. Current graph and semantic DEFER. Hypotheses: A+vocabulary suffice, B needed only Q1/Q2/Q11 at L; E1 closes definition/answerability gaps without models. All UNMEASURED.

### 12. Retained R2/R3 traceability (normative)
| Requirement | Design | Tasks | Tests/evidence |
|---|---|---|---|
| R2-1 mandatory comparison, pins, AGE, Graphiti | 7,9 | 5,13-17 | N1,N9,N11; versions.lock/results |
| R2-2 safe harness | 5,6 | 6,11 | H1-H14, zero-dial log |
| R2-3 parity, RDF, deletion, memory metric | 3,9,10 | 5,7,12-16 | N1-N10, fixture.lock |
| R2 P1 assertion identity/replay | 1,2,7 | 3,6a,14 | N8,Q10a-c,N20 |
| R2-4 audit | Current state | 1,2 | T1/inventory |
| R2-5 decisions/slices | 0,11 | 8,10,18 | T3, sweep |
| R2-6 review | 12 | 9,10 | T2, digest and receipt |
| R3 metric fixture | 4,9 | 1,5a,19 | N12,N13,N21 |
| R3 draft/certification and answerability | 1,8 | 5a,19,20 | N12,N14 |
| R3 SQL and upstream trust | 5,6,8 | 6,19b,21 | H11,H12,N15,N16,N17,N19 |
| R3 Ossie/model roles | 8 | 5b,5c,20,21 | N17,N18,M12 |
| R3 comparison/kill | 11 | 7,8,22 | T4, semantic matrix |
### 13. R4 traceability matrix (S0 `traceability.md` expands this)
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
  low-entropy ids, and fails open on key deletion unless a fail-closed fallback exists. The default
  is authority-first forget with a fail-closed source block (section 2). A source-level watermark or
  epoch is defense in depth there, not proof.
- **A shared multi-tenant Auto Ontology instance with filtering.** Rejected: unfiltered ingestion,
  embeddings and query history would cross tenants. Per-tenant instances or DEFER.
- **Comparing E1 directly against E0-as-is.** Rejected as circular, because E1 would win on fixable
  bugs. E0c is the fair baseline.
- **Counting candidate A's missing stores as failures.** Rejected: that would bias the decision
  toward a graph. NOT_APPLICABLE plus a separate gaps table.
- **Adopting Fuseki, Oxigraph, Graphiti or Auto Ontology now, or a physical medallion lake.**
  Rejected because no measured comparative evidence or owner-authorized adoption exists.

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
  - Unreviewed PR #3063 and R4 fixes: full-document review against the exact R4.1 candidate digest is required.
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
