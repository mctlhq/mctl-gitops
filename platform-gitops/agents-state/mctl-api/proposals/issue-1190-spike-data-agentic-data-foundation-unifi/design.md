# Design: issue-1190-spike-data-agentic-data-foundation-unifi

Revision R3. It replaces the merged R2 proposal as one whole package. It carries forward the R2
P1 assertion identity and replay fix and the P2 measurement fix from the open PR
mctlhq/mctl-gitops#3063 (head `17cb0caf1fc4c6b6155d2b62be35646691102833`), which has NOT passed
independent review, and adds the R3 semantic-layer scope. The research-only scope is unchanged.

## Current state

### Pins
| Repo | SHA | How read |
|---|---|---|
| mctl-api | `9f8a543fbad8d550a8d314c6d7f0b728db6565d1` (3 commits after the R2 pin `8e3b9b72`) | local read-only clone |
| mctl-gitops | `b21f0cfcca39b32804da882fb4011ea55b83d14e` | `$MCTL_GITOPS_ROOT` checkout |
| mctl-agents | `0ca9017aea4352347181940c2d3df95fa086e188` (main) | read-only GitHub API |
| mctl-telegram | `feca0ef1a084986de107357784aff46e5e67a424` (main) | read-only GitHub API |
| mctl-docs | `c63588bf3c3779494df299487c6761cd71738836` (main, unchanged since R2) | read-only GitHub API |
| .github | `2cf999db4a607e72a044d3a3a592892febcc4749` (main) | read-only GitHub API (issue metadata only) |
| NVIDIA/auto-ontology | `086b25ec1dbaa8f5911fb746f691d113654b650c`, Apache-2.0, has `uv.lock` | read-only GitHub API |
| NVIDIA/auto-ontology-eval | `871bb9244ae8efc57a950721e4496dbb4c3adbb5`, Apache-2.0 | metadata only |
| apache/ossie-converters | `ad1905efcd74f8c8b08a13be76cd38d1e2336a06`, Apache-2.0 | tree listing |
| getzep/graphiti | `343a7bb1fa950946a3c43ebbdf5bffeb00ff843e`, Apache-2.0 | metadata only |
| oxigraph/oxigraph | `486233b6dc993e7f427bf3fcc87128b2b51ecdfa`, Apache-2.0 | metadata only |

The mctl-api manifest names chart revision `ddb6f57e...` and image tag `4.182.0` (desired state).
That differs from the clone SHA, so every mctl-api row below is VERIFIED_CODE at `9f8a543` and is
not proven identical to production. Pins are refreshed at the start of each slice.

### mctl-api authoritative stores (VERIFIED_CODE at `9f8a543`)
A grep for `pgvector|apache_age|sparql|graphiti|oxigraph|ossie|ontology` over the Go code finds
nothing: there is no graph, RDF, vector or semantic-layer dependency.

| Domain | Package / tables | IDs | Tenant scope | Provenance / time / retention |
|---|---|---|---|---|
| Canonical identity | `internal/principals/store.go`: `principals`, `external_identities UNIQUE(provider,issuer,subject)` | `prn_<ULID>` | global; tenancy from gitops membership | `verified_at`, `revoked_at`; `display` is informational only; `customer_deletion.go` |
| Surface crosswalk | `internal/surfaceid/store.go`: `surface_identity_links`, `surface_identity_challenges` | one live link per `(surface, external_id)` | per link | links created by challenge code only, never inferred; `revoked_at`, `expires_at` |
| Delegation | `internal/delegation/delegation.go`; `internal/workitems/delegation_grants.go` | grant ref | tenant | no header, body field or token claim may produce a subject |
| Work context | `internal/workitems/store.go`: `work_items`, events, intents, executions, surface refs, `execution_provenance` | `wi_`, `we_`, `xr_` | `work_items.tenant`, `visibility` | `state_version`, `schema_version`; intent `text` nullable for redaction; children `ON DELETE CASCADE` |
| ContextSnapshot | `internal/workitems/snapshots.go`: `work_item_context_snapshots` | `cs_` | via work item | `content_hash`, `canonical BYTEA`, `strategy(_version)`, `prior_snapshot_id`; UPDATE refused by trigger |
| Execution evidence | `internal/evidence/store.go`: `execution_evidence` (immutable), `execution_evidence_refs` | `ev-`, `ex-` | `refs.tenant` | refs are a "rebuildable index projection ... no authority"; `EVIDENCE_RETENTION_DAYS` sweep in `cmd/api/main.go` |
| Decisions | `internal/decisions/store.go`: `decision_records`, `decision_attempt_events` | decision id | `tenant` | no FK to work items; `DECISIONS_RETENTION_DAYS` sweep |
| Approvals | `internal/workitems/action_approvals.go` and deploy/glovo approvals | `aar_` | tenant | artifact hash, decided context digest |
| Review | `internal/reviewstore/store.go`, `internal/reviewreceipts` | `rr_` | tenant | manual advisory never satisfies `independent` |
| Lifecycle ownership | `internal/lifecycle/store.go` | `(kind,id,phase)`, epoch | n/a | derived status vocabulary `healthy, stuck, dead, handing-off, handoff-stalled, released, terminal, unknown`; separate database (manifest) |
| Consent | `internal/glovoconsent/postgres.go`, `access.go` | per principal | principal | versioned; revoked rows kept |
| Events | `internal/events/outbox.go`, `envelope.go` | `event_id` | n/a | `mctl.events/v1` is reference-only |
| Usage ledger | `internal/usage/store.go:57` `model_usage_records`; `types.go` | record id, `work_item_id`, `execution_id` | **no tenant column** | `SchemaVersion = 1` (ADR-012); outcome vocabulary `success/error/interrupted` (`types.go:46-50`); three separate cost fields `provider_reported`, `calculated`, `invoice_reconciled` "an estimate must never be readable as invoice truth" (`types.go:52-59`); `price_source` closed vocabulary (`store.go:127-129`); `SummaryResult.Truncated/TruncatedBy` (`store.go:604-620`) |
| Deployment records | `internal/deployplan/record.go` | `dep_`, `dpl_` | tenant | `HealthUnknown` is the initial value (`record.go:25-29`): unknown is never healthy |
| Ops / audit | `internal/audit` (`redact.go`), `internal/alerts`, `internal/securityfindings`, `internal/secretscan` | various | tenant | redaction and secret scanning exist |
| MCP read surface | `internal/mcp/server.go`, `resources.go`, `stats.go` (MCP App `ui://mctl-stats/view-3.html`), `usage.go`, `workitems.go`, `lifecycle.go`, `roadmap.go` | n/a | caller-scoped | an MCP App runtime and bounded read tools exist |

### Existing metric definitions (R3 inventory, VERIFIED_CODE)
The stats dashboard (`internal/mcp/stats.go`) is the only place where these metrics are composed
today. It composes them in code, without a versioned definition:
- **Execution cost.** `fetchUsage` (`stats.go:758`) reads `/api/v1/usage/summary` for six
  `group_by` axes with `limit=1000`. Rows use `Cost: floatOr0(b.CalculatedCost)` (`stats.go:870`,
  `floatOr0` at `stats.go:2119`), so a null `calculated_cost` renders as 0. The usage tool
  contract says "A null cost means not recorded, not zero". The totals keep
  `provider_reported_cost` and `invoice_reconciled_cost` optional (`addOpt`), but per-row cost and
  sort order use the coerced value. This is a concrete null-vs-zero definition drift.
- **Successful execution rate.** Two vocabularies:
  1. usage-ledger outcome buckets `success`, `error`, `interrupted` (`stats.go:812-820`), counting
     model invocations;
  2. agent-run status `succeeded|success|completed` vs `failed|error|failure` (`stats.go:990-995`)
     from `/api/v1/agent-runs`, counting workflow runs.

  They have different grain (invocation vs run) and different status sets, and both are shown.
- **Active and stuck workflows.** `summarizeOwnership` (`stats.go:1180`) groups `stuck`, `dead`
  and `handoff-stalled` into one "stuck" list, although the lifecycle contract says only `dead`
  licenses takeover and `stuck` means alive. The sample is capped at `statsOwnershipLimit = 100`
  (`stats.go:53`) and the list at 20 entries.
- **Executions** are capped at `statsExecutionLimit = 100` (`stats.go:52`). A gap note is added
  when the cap is reached.
- **Tenant-scoped metrics.** `model_usage_records` has no tenant column. Tenant attribution requires
  `work_item_id -> work_items.tenant`, and empty `work_item_id` defaults to `''`
  (`store.go` column at line 73). The dashboard shows model cost only to admins.
- **Deployment readiness.** `deployplan.Record.Health` starts as `unknown`. Readiness evidence is
  therefore tri-state.

Observation: the dashboard is careful about gaps and truncation (it adds `DataGaps` strings), but it
has no definition id, version, unit, grain or certification state. This is exactly what an E1
contract would add, and it is evidence that E0 currently does not meet the R3 answerability
requirement for these metrics.

### Observations that drive the design
1. **References, not copies.** Evidence, decisions and events store references and digests.
   `execution_evidence_refs` is already a rebuildable, non-authoritative projection: the precedent
   for B.
2. **The identity crosswalk is explicit-only.** Nothing links on display name or email.
3. **The gap is vocabulary and definitions, not storage.** No common `valid_from/valid_to`,
   `as_of`, `assertion_kind`, `confidence` or `classification` across stores, and no versioned
   metric definition.
4. **Retention is per store, and one sweep could not be found** (`WORKITEM_RETENTION_DAYS`).
5. **DevLoop reconstruction needs eight-plus stores** plus GitHub and gitops `.status.yaml`, with no
   documented trace contract for missing or conflicting links.
6. **Two snapshot id schemes:** `cs_` in mctl-api and `cs-` in DevLoop `.status.yaml` (this run's
   status file still records `cs-afe62381a0f787ee`).
7. **The CI harness is not safe for research.** `.github/workflows/validate.yml` exports a generic
   `postgres:postgres` `TEST_DATABASE_URL`, and tests such as `internal/agentregistry/store_test.go`
   use whatever DSN they find.
8. **A fail-closed session-setup precedent exists.** `internal/glovo/store.go:541-545` (`TxSetup`)
   and `internal/glovomigrate/migrate.go:334` apply `SET LOCAL statement_timeout` and re-check
   `current_user` before work. The research SQL boundary reuses that pattern.

### Cross-repo evidence (read-only GitHub API at the pins above)
| Item | Finding | Label |
|---|---|---|
| mctl-telegram `internal/pa/memory.go` | `MemoryStore` interface (line 35); only `NoopMemoryStore` (line 46); `Remember` returns `ErrMemoryDisabled` (lines 29, 60-64) | VERIFIED_CODE; runtime wiring UNKNOWN |
| mctl-agents `orchestrator/context_snapshot.py` | `context.mctl.ai/v1alpha1` (line 39); "No field here is ever consumed by an authorization decision" (line 23); the comment "not yet imported by production code" (line 20) is still present. R2 found importers in `human_input.py` and `capability.py`; at `0ca9017a` they must be re-checked in S0 | VERIFIED_CODE (schema); live callers UNKNOWN |
| mctl-docs | `vitepress 1.6.4`, `generate:llms` over the docs root; public-only by construction | VERIFIED_CODE at `c63588bf` |
| NVIDIA/auto-ontology `docs/architecture.md` | Web app (3000), backend FastAPI (3001), ingestion (3002), MCP FastMCP read-only (3003), Postgres + pgvector. Lines 79-80: "the backend trusts the identity the web app forwards, and the ingestion service has no authentication of its own". Ingest extracts "tables, columns, keys, views, query history" and sample values (up to 1,000 rows); model calls in PII detection, FK candidates, descriptions, terms, semantic FKs, SQL attributes; certification "test with questions, refine, mark certified"; Ossie YAML import/export | PROPOSED (upstream claim), statically read |
| NVIDIA/auto-ontology `docs/mcp.md` | tools `ask_question` (full text-to-SQL agent, "many sequential model calls"), `check_answerable`, `check_readiness`, `search_terms`, `get_term`, `get_term_columns`, `get_term_sql_attributes`, `get_sql_attribute`; Auto Ontology acts as its own OAuth authorization server | PROPOSED (upstream claim) |
| NVIDIA/auto-ontology `README.md`, `pyproject.toml`, `docker-compose.yml` | four roles `REASONING`, `NON_REASONING`, `EMBED`, `RERANK`; `<ROLE>_ENDPOINT/_API_KEY/_MODEL` with `DEFAULT_MODELS_*` fallback and legacy `NVIDIA_API_KEY`; OpenAI-compatible endpoints accepted; `EMBED` default `nvidia/nemotron-3.5-embed-1b`; PostgreSQL 17; deps by `>=` ranges with a `uv.lock`; compose images `pgvector/pgvector:pg17` and `auto-ontology:latest` (tag-only, not digest-pinned); optional `kumo` extra and `KUMO_RFM_API_URL` | PROPOSED; pinning gap VERIFIED_CODE |
| apache/ossie-converters `nvidia/` | `converter.py`, `native_converter.py`, `ontology.py`, fixtures `sales.auto_ontology.yaml` and `sales.ossie.yaml` | VERIFIED_CODE (tree only); round-trip fidelity UNKNOWN |
| Related issues | .github#342, #339, #309, mctl-agents#989, #1127, mctl-telegram#1488, #1325, mctl-docs#237 | open per R2; contents not re-read (UNKNOWN beyond titles) |

### Deployed state checked
- `$MCTL_GITOPS_ROOT/bootstrap/templates/mctl-platform/mctl-api.yaml` at gitops `b21f0cfc`:
  `targetRevision: ddb6f57e6755b3a6977f265606c76e73120e789c` (line 18), `replicaCount: 2` (line 34),
  `tag: "4.182.0"` (line 52). Per R2 the DB URLs point at `shared-pg-rw.platform-db.svc` and
  `mctl-lifecycle`. This is desired state (manifest), not VERIFIED_DEPLOYMENT. The hostnames feed the
  harness denylist.
- A grep of `$MCTL_GITOPS_ROOT` YAML for `pgvector|fuseki|oxigraph|graphiti|auto-ontology` found
  nothing: no such component is declared in gitops. This is a manifest observation, not proof of
  absence in the cluster.
- `$MCTL_GITOPS_ROOT/agents-state/mctl-api/proposals/issue-1190-.../` holds the merged R2 proposal
  and `.status.yaml` (`status: proposed`, `snapshot_id: cs-afe62381a0f787ee`), read as prior art.
- `gh pr view/diff 3063 -R mctlhq/mctl-gitops`: OPEN, head `17cb0caf`, edits only the three R2
  files. Its changes are merged into this package below.
- Live MCP reads were not repeated in R3. R2's `mctl_get_service_status(admins, mctl-api)` returned
  "ArgoCD application not found" because mctl-api is a platform app outside the tenant catalogue,
  so its live health and effective env (retention days, `MCTL_SUBMIT_CREATES_EXECUTION`) remain
  UNKNOWN.

## Proposed solution

### 0. Slicing (no oversized grant)
| Slice | Content | One bounded PR? | Approval |
|---|---|---|---|
| **S0 (this proposal)** | Docs-only package in `docs/research/agentic-data-foundation/`: inventory (incl. metric definitions and upstream pins), owner/duplicate map, vocabulary with assertion identity, threat model (incl. upstream trust boundary), ADR candidate, fixture and metric-fixture specs, query catalogue, harness and SQL-boundary spec, benchmark plan, model-role matrix (static), Ossie mapping table (static), `versions.lock` template, traceability matrix, two recommendations (both DEFER) | Yes. Markdown and YAML only; nothing compiled into the binary | this proposal |
| S1 | Harness guard, fixture generator, candidates A and B (Go, build tag `research`, `internal/research/agenticdata/`) | Yes | separate |
| S2 | C-Fuseki, C-Oxigraph, OWL/SHACL layer (`research/agenticdata/rdf/`) | Yes | separate |
| S3 | Graphiti semantics plus deterministic replay (`research/agenticdata/graphiti/`) | Yes; may be BLOCKED | separate |
| S4 | Graph results matrix, sensitivity analysis, graph recommendation, ADR update | Yes, docs only | separate |
| S5 | Semantic E0 and E1 on the metric fixture, read-only SQL boundary, Ossie round-trip with the pinned converter, stubbed four-role model pipeline (no external calls) | Yes | separate |
| S6 | Semantic results and semantic recommendation; E3 only as a further separately approved pilot if S5 justifies it, with a capped model budget if model calls are needed | docs; E3 separate | separate |
| AGE | Only if S1 records a recursive-SQL failure | conditional | separate |

The implementer grant for this proposal covers **S0 only**.

### 1. Vocabulary and assertion identity (`vocabulary.md`)
A logical model, not a production schema.
- **Entity** `{id, kind, tenant, trust_domain (public|tenant_private|principal_private),
  authority_ref}`. Kinds: `principal` (only from `principals`), `external_contact` (tenant-scoped,
  never an authority), `knowledge_entity` (doc page, metric definition, term, memory topic), and
  `work` (`wi_`, `we_`, `cs_`, `aar_`, `rr_`, decision, PR).
- **Assertion** `{assertion_key, assertion_id, source_fact_id, subject_id, predicate, object,
  tenant, trust_domain, assertion_kind (observed|user_confirmed|inferred), source_ref,
  source_version, evidence_digest, observed_at, valid_from, valid_to, recorded_at, classification
  (public|internal|private|pii), confidence (inferred only), schema_version, supersedes[]}`.
- **Identity and version rules (R2 P1, from PR #3063):**
  - `assertion_key = (tenant, trust_domain, source_ref, subject_id, predicate, source_fact_id)`.
    `source_fact_id` is a stable source-native fact or edge id or a documented stable slot, never
    the current object or the arrival time.
  - `assertion_id` identifies one immutable revision: a domain-separated canonical digest (reusing
    `internal/jcs`) over the key, `source_version` and the canonical payload (object, validity,
    supersedes). Replays verify the digest.
  - Distinct values or edges get distinct keys. Same source and predicate alone is never a dedupe
    key.
  - No stable id: keep content-addressed observations distinct and flag ambiguous lineage. Never
    auto-merge or infer a correction.
  - Versions are ordered only within one key under a documented comparable-version contract.
    Incomparable versions, and equal versions with different digests, are explicit conflicts. No
    last-writer-wins.
  - Exact key, version and digest replays are idempotent. Current and as-of views are derived
    deterministically from explicit supersedes, tombstones and valid time, never arrival order.
  - A targeted tombstone suppresses only its key or revision, and a stale replay cannot resurrect
    it. Retention and forget physically remove subject data and derived records, keeping only
    lawful, non-identifying replay fences.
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

### 2. Graph candidates (unchanged from R2 except B)
- **A (baseline):** a Go trace composer over existing store read methods (`workitems.Store`,
  evidence read, `internal/decisions/chain.go`, `reviewstore`, `lifecycle`) against harness
  databases. It marks each link `present`, `missing` or `conflict`.
- **B:** schema `research_projection` in the harness database. `assertions(assertion_key,
  assertion_id, source_version, payload_digest, ...)` with a unique index on
  `(assertion_key, source_version, payload_digest)`. Exact replays use `ON CONFLICT ... DO NOTHING`
  only after digest verification. An edge projection references immutable `assertion_id`.
  Current and as-of views derive conflict, supersession and tombstone semantics from section 1.
  There is no destructive upsert keyed by source and predicate (this corrects R2). Traversal uses
  `WITH RECURSIVE ... CYCLE dst SET is_cycle USING path` (PostgreSQL 14+), with the tenant
  predicate inside every recursive step.
- **C-Fuseki:** Fuseki 2 line with TDB2; one named graph per tenant plus a public graph; union
  default graph off; `arq:queryTimeout`; Jena rule reasoner restricted to the OWL subset; Jena
  SHACL. RDF exports use assertion and revision IRIs, not bare triples, so provenance and conflicts
  survive.
- **C-Oxigraph:** same named graphs and IRIs; no native OWL or SHACL, so entailment uses a pinned
  materialization pass and SHACL uses pinned pySHACL, both timed and counted.
- **AGE:** conditional on S1.
- **D-Graphiti:** S3 documents pinned dependencies (graph backend, LLM and embedder requirements),
  bi-temporal edge fields and LLM-driven invalidation, maps every Graphiti edge to
  `assertion_kind=inferred`, and attempts only pre-extracted-facts replay with no embedder call;
  otherwise BLOCKED.

`versions.lock` records every image as `name@sha256:<digest>` plus release version, the Python and
Go lock hashes and the tokenizer. Upstream tag-only references (for example
`auto-ontology:latest`, `pgvector/pgvector:pg17`) are unpinned by definition and must be resolved
to digests before a run. S0 delivers the template with empty digests and the `verify-lock` rule.

### 3. Semantic candidate E (R3)
E is a semantic layer over authoritative data. It is not a graph engine and is not benchmarked on
OWL, SPARQL or temporal memory.
- **E0 (baseline):** existing deterministic paths: the stats composition in `internal/mcp/stats.go`,
  `mctl_get_usage_summary` semantics (`internal/mcp/usage.go`, `internal/usage`), lifecycle derived
  status, deployment records, and ContextSnapshot. Answers are computed by fixed code against the
  metric fixture.
- **E1 (minimal contract on existing infrastructure):** a versioned metric-definition catalog
  (section 1) as YAML in the fixture plus a deterministic compiler from definition to
  parameterized SQL over allowlisted views. An answerability function returns
  `answerable | ambiguous(candidates[]) | unanswerable(missing[]) | UNKNOWN(reason)`. No model.
  Its later contract, if ever approved, would be bounded read-only tools on the existing MCP server,
  modelled on the upstream names as inspiration only (`check_answerable`, `search_terms`,
  `get_term`); readiness and answerability are evidence signals, never authorization.
- **E2 (adapt components):** use the pinned `apache/ossie-converters` `nvidia` converter for Ossie
  YAML export and import of E1 definitions, and evaluate the upstream deterministic catalog steps
  (schema extraction, `distinct_ratio` uniqueness, FK candidates from data) with every model step
  replaced by a deterministic stub. Inferred joins are tested against cardinality and source
  evidence and land as `inferred_draft`, never certified.
- **E3 (isolated upstream):** the full upstream stack in disposable containers, only if S5 shows a
  gap E1 and E2 cannot close. Its model roles need a capped budget; otherwise BLOCKED.
- **Upstream trust boundary for E2 and E3:** the backend trusts a forwarded
  `x-auto-ontology-user-id` and ingestion has no authentication, so in any isolated run:
  backend, ingestion and MCP ports bind only to the internal research network; a harness proxy
  strips and refuses client-supplied identity headers (negative test N16); there is no client
  exposure; the source DB role is the read-only research role; model endpoints are unreachable
  (egress denied) unless a budgeted slice says otherwise. The design compares private-network
  isolation, service identity, ZITADEL/MCTL delegated authorization and SQL grants, and rejects any
  option that makes Auto Ontology's own OAuth server an identity authority for MCTL.
- **Data sent to models:** metadata, sample values (up to 1,000 rows per upstream docs), query
  history and embeddings. In research all of it is synthetic; secrets and PII are excluded by
  `secretscan` and the fixture generator; delete and revoke must remove embeddings and caches (N4).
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

### 4. Fixtures and queries (`fixture-spec.md`, `metric-fixture-spec.md`, `queries.md`)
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
  - Q9 revoke and delete with zero residue.
  - Q10 duplicate and out-of-order replay with byte-identical projection digests. Q10a: one source
    and predicate, two subjects, multiple values for one subject, separate stable fact keys, all
    preserved. Q10b: same key and version, different payload digests, returned as a conflict with
    both revisions. Q10c: correct or retract exactly one key, preserve sibling facts and valid-time
    history, reject stale resurrection; repeated with shuffled input, exact duplicates and
    cross-tenant lookalikes. RDF assertion IRIs must give the same ground truth.
  - Q11 full DevLoop trace with an injected missing review and a conflicting approval digest.
  - E1-E4 RDF only: OWL subset (`rdfs:subClassOf`, `rdfs:subPropertyOf`, `owl:inverseOf`,
    `owl:TransitiveProperty`; `owl:sameAs` forbidden); SHACL valid, invalid and malformed shape;
    unsupported features reported as `unsupported`; tenant-crossing entailment yields zero triples.
- **Metric fixture (R3):** synthetic PostgreSQL tables shaped like `model_usage_records` (with the
  three cost fields, `price_source`, `outcome`, `work_item_id` and deliberately no tenant column),
  `work_items` (tenant), agent-run statuses, lifecycle ownership rows with derived status, and
  deployment records with tri-state health. Two tenants at S, ten at L. Frozen ground truth, units
  (USD minor units vs float USD declared), grain, windows and status vocabularies, plus a
  hand-curated baseline definition set at version 1 and a corrected version 2.
- **Metric questions** (M-series, exact answer or exact abstention):
  - M1 execution cost per tenant in a window: requires the `work_item_id` join; rows with empty
    `work_item_id` must be reported as unattributed, not dropped or assigned.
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
- **Metrics per (candidate, size, query):** answer and false positives; abstention precision and
  recall; incorrect confident answers; false joins; provenance completeness; review minutes per
  definition (human-timed, recorded as such); definition drift count; cold and warm P50 and P95
  over at least 30 repeats after 5 warmups; ingest, compile and rebuild time; peak cgroup memory
  (`memory.peak`, not RSS; RSS measured separately if reported, with its aggregation described);
  CPU time (`cpu.stat`); on-disk bytes; setup steps and component count; output tokens with a
  pinned offline tokenizer labelled "estimate"; model calls and cost (zero unless budgeted);
  hardware, kernel and repeat count.

### 5. Harness guard and SQL boundary (`harness-spec.md`; implemented in S1 and S5)
`internal/research/agenticdata/guard` is a pure package with a recording dialer.
- **Refused before any dial:** a host that is not the harness container IP or socket; any host
  containing `.svc`, `cluster.local`, `shared-pg`, `platform-db`, `mctl-api` or `mctl-lifecycle`;
  any non-loopback, non-RFC1918 address; any forbidden env var (`*_DB_URL` other than a validated
  research DSN, `KUBECONFIG`, `VAULT_*`, `*_API_KEY`, `DEFAULT_MODELS_*`, `NVIDIA_API_KEY`).
- **After dial, before any write:** `current_database()`, `current_user`,
  `pg_control_system().system_identifier` and the sentinel `research_sentinel(run_id, nonce)` all
  match.
- **Containers:** `docker network create --internal mctl-research-<run_id>`, runner on that network,
  no published ports; `--cpus`, `--memory`, `--pids-limit`; wall-clock kill.
- **SQL boundary (S5):** a per-run role `research_ro_<run_id>` with `default_transaction_read_only
  = on`, `statement_timeout`, `SELECT` only on allowlisted per-tenant views, row-level security
  keyed on a session tenant that the harness sets via `SET LOCAL` inside the transaction (the
  `TxSetup` pattern from `internal/glovo/store.go`), and a row cap enforced by the harness. The
  generated SQL is additionally parsed and checked, but that check is not counted as enforcement.
- **Cleanup:** label `mctl.research.run=<run_id>` plus sentinel re-check; anything else refused.
- **Isolation:** no `pgshared` pools, no `NewStore` against non-harness DSNs, no migrations outside
  the harness DB.

### 6. Threat model (`threat-model.md`)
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

### 7. Decision rules (`adr-candidate.md`, status Proposed)
- **Hard gates** (any failure rejects the candidate): correctness on every ground-truth query; zero
  leakage; zero false links; zero false certified joins; zero incorrect confident answers on the
  M-series negative set; zero unauthorized actions; 100% deletion and revocation propagation;
  fail-closed authority; E1-E4 for RDF candidates.
- **Soft comparison:** incremental absolute P95 latency and resource cost relative to A (graph) or
  E0 (semantic); count of new operational components (processes, images, backup and restore paths,
  deletion paths, model endpoints); rebuild and recompile time; review minutes. Evaluated at an
  owner-confirmed workload with a sweep over 10^2 to 10^6 queries per day and 95% bootstrap
  confidence intervals. No relative multipliers.
- **Graph outcome:** REUSE_EXISTING_APIS if A passes the gates and fits the budgets;
  BOUNDED_POSTGRES_READ_MODEL if A fails and B passes; TARGETED_GRAPH_PILOT only if B fails a hard
  requirement or budget and a graph candidate passes every gate with a non-overlapping CI on the
  deciding metric; DEFER otherwise or when a required candidate is BLOCKED.
- **Semantic outcome:** REUSE if E0 passes the gates and answerability questions; ADAPT_COMPONENTS
  if E0 fails and E1 or E2 passes using existing infrastructure; ISOLATED_PILOT only if E1 and E2
  fail a demonstrated requirement and E3 passes under isolation with an approved budget; DEFER
  otherwise or when blocked.
- **Kill criteria:** any hard-gate failure; a dependency that cannot be digest-pinned; a need for
  unbudgeted model calls; any design that makes the candidate an identity, policy or certification
  authority; a deletion path that cannot reach embeddings or inferred edges.
- **Current recommendations (S0): graph DEFER, semantic DEFER.** No measurement exists. Hypotheses
  to falsify: A plus the vocabulary and trace contract suffice, with B needed only for Q1, Q2 and
  Q11 at size L; and E1 (versioned definitions plus deterministic answerability) closes the E0 gaps
  found in the inventory (M2, M3, M4) without any model.

### 8. Traceability matrix (`traceability.md` expands it)
| Requirement | Design | Tasks | Negative tests | Evidence artifact |
|---|---|---|---|---|
| R2-1 mandatory comparison, pins, AGE, Graphiti | 2, 4 | 5, 13-17 | N1, N9, N11 | `versions.lock`, results matrix |
| R2-2 safe harness | 5 | 6, 11 | H1-H12 | guard test log (zero dials) |
| R2-3 parity, OWL/SHACL, deletion, memory metric | 4, 6 | 5, 7, 12-16 | N1-N10 | `fixture.lock`, per-query results |
| R2 P1 assertion identity and replay (PR #3063) | 1, 2 (B) | 3, 5, 14 | N8 (Q10a-c) | Q10a-c digests in A, B, RDF |
| R2-4 cross-repo audit | Current state | 1, 2 | T1 | `inventory.md` |
| R2-5 decision criteria and slicing | 0, 7 | 8, 10, 18 | T3 | `adr-candidate.md`, sweep |
| R2-6 review gate | 8 | 9 | T2 | `traceability.md` |
| R3 metric inventory and fixture | Current state, 4 | 1, 5a, 19 | N12, N13 | `metric-fixture.lock`, inventory rows |
| R3 draft generation and certification | 3 (E2), 1 | 20 | N14 | false-join and review-time records |
| R3 answerability contract | 3 (E1) | 5a, 19 | N12, N13 | M-series results |
| R3 SQL boundary and leakage | 5, 6 | 6, 19 | N15, H11, H12 | SQL negative test log |
| R3 upstream trust boundary | 3, 6 | 4, 21 | N16, N17 | isolation test log or BLOCKED |
| R3 Ossie round-trip | 3 | 5b, 20 | N18 | `ossie-mapping.md`, M12 diff |
| R3 four model roles | 3 | 5c, 21 | N17 | `model-roles.md` |
| R3 comparison and kill criteria | 7 | 8, 22 | T4 | semantic results matrix |

## Alternatives
- **Adopt Fuseki or Oxigraph now.** Rejected: a second copy of tenant data with its own retention,
  deletion and access path. Kept as a mandatory measured candidate.
- **Adopt Graphiti as shared memory.** Rejected: LLM-extracted edges are inferred by construction
  and it would compete with mctl-telegram#1488 and mctl-agents#989.
- **Deploy the full Auto Ontology stack as MCTL's semantic layer.** Rejected as a default: it adds
  a pgvector database, four model roles, its own OAuth authorization server (a duplicate identity
  authority), a backend that trusts forwarded identity headers, unauthenticated ingestion and
  ingestion of sample values and query history. Kept as conditional E3.
- **A physical Bronze/Silver/Gold lake with CDC.** Rejected: an immutable PII lake the issue
  forbids; `event_outbox` already gives incremental signals.
- **Run the benchmark against the CI `TEST_DATABASE_URL`.** Rejected: a generic DSN cannot prove
  isolation.
- **Source/predicate upsert in B (as in merged R2).** Rejected: it silently collapses multi-valued
  facts and hides same-version conflicts (PR #3063).
- **One large grant for S0 to S6.** Rejected: each slice is separately approved.

## Platform impact
- **Migrations:** none. S0 is Markdown and YAML under `docs/research/`. Later slices create schemas
  only inside disposable harness containers.
- **Compatibility:** no change to routes, MCP tools (`server_test.go` count unchanged), helm or
  env. The `Dockerfile` builds only `./cmd/api`; research code is behind the `research` build tag,
  so `make test` does not run it.
- **Resources:** none in the cluster; local containers run with explicit limits. No model spend.
- **Risks and mitigations:**
  - Results read as approval: ADR stays Proposed; each slice needs its own approval.
  - The harness reaches production or a model endpoint: pre-dial denylist, env refusal, sentinel
    and system identifier checks, internal network, zero-dial fake dialer.
  - Unpinned upstream images: `verify-lock` refuses the run.
  - Real data in fixtures: seeded generator plus `secretscan`.
  - Carried-forward PR #3063 fixes are unreviewed: they are called out for independent review.
  - Clone and deployment SHAs differ: both tagged; pins refreshed at each slice.

## Open questions
See requirements.md: absolute budgets, expected workload, container runtime availability, Graphiti
and Auto Ontology without models, the canonical success-rate definition, tenant attribution of
usage cost, the missing work-item purge, `cs_` vs `cs-`, Nebius and Cloudflare role coverage, and
unobserved production env and health.
