# Agentic data foundation, unified knowledge graph and governed semantic layer: R3 research decision package (spike, research only)

## Context

Issue mctlhq/mctl-api#1190 is the umbrella research spike (P2). It asks whether MCTL needs a shared,
provenance-aware, agent-ready data contract and a bounded read model across the Personal Assistant
(PA), the Knowledge Platform, DevLoop and the operational agents, or whether the existing
authoritative PostgreSQL stores and APIs with on-demand joins already suffice. The graph answer is
one of REUSE_EXISTING_APIS, BOUNDED_POSTGRES_READ_MODEL, TARGETED_GRAPH_PILOT or DEFER. R3 adds a
separate semantic-layer answer: REUSE, ADAPT_COMPONENTS, ISOLATED_PILOT or DEFER. Both must be
backed by evidence. The issue authorizes no implementation, production schema change, new service
or database, paid vendor, live agent execution, real-data ingestion or external model call.

This is revision R3. It is one whole package that replaces the merged R2 proposal. It contains:
- the R2 hard requirements (mandatory practical comparison of A, B, C-Fuseki and C-Oxigraph, plus
  Graphiti semantics; a fail-closed harness; benchmark parity; a pinned cross-repo audit; justified
  decision criteria; traceability; bounded slices);
- the R2 P1 assertion identity and replay corrections and the P2 measurement correction from the
  open, not independently reviewed PR mctlhq/mctl-gitops#3063, carried forward here and NOT claimed
  to have passed review;
- the R3 addendum: candidate E (a governed semantic layer, compared as E0 to E3), NVIDIA Auto
  Ontology and Apache Ossie as upstream inputs, and their trust boundary, model roles and metric
  answerability.

The implementer grant for this proposal covers Slice S0 only: a documentation-only decision
package. Every later slice needs its own proposal and owner approval. Until the benchmark slices
have run, both recommendations are DEFER.

## User stories

- AS the platform owner I WANT a pinned inventory of authoritative entities, identities, events,
  consent, decisions, outcomes, memory sources and metric definitions across mctl-api, mctl-agents,
  mctl-telegram, mctl-docs, .github and mctl-gitops SO THAT any read model or semantic layer reuses
  existing authority instead of duplicating it.
- AS the platform owner I WANT A, B, C-Fuseki and C-Oxigraph measured on identical frozen data and
  queries, a Graphiti semantics comparison, and E0 to E3 compared on shared metric and answerability
  scenarios SO THAT adoption decisions rest on measurements.
- AS a security reviewer I WANT a harness and a read-only SQL execution boundary that refuse any
  non-disposable or unverified database, endpoint, model egress or unscoped query before they act
  SO THAT the research can never touch production or leak across tenants.
- AS a PA and DevLoop maintainer I WANT a common vocabulary with a stable assertion key, an
  immutable revision identity, provenance, observed and valid time, as-of, assertion kind,
  classification, confidence, schema version and tenant scope SO THAT agent context can be
  explained, corrected and deleted without losing or merging facts.
- AS a dashboard and agent consumer I WANT each metric to carry a versioned, owner-certified
  definition (unit, grain, window, status vocabulary, source version) and an explicit
  answerable/ambiguous/UNKNOWN signal SO THAT agents never return a confident wrong number.
- AS an independent reviewer I WANT a traceability matrix from every R2 and R3 requirement to
  design, task, negative test and evidence SO THAT I can review the whole package before the owner
  decides.

## Acceptance criteria (EARS)

### Inventory and audit (R2-4, R3)
- WHEN the S0 package is delivered THE SYSTEM SHALL contain a source-linked inventory in which every
  row carries a pinned commit SHA and exactly one label: VERIFIED_CODE, desired state (manifest),
  VERIFIED_DEPLOYMENT, PROPOSED, UNKNOWN or BLOCKED.
- THE SYSTEM SHALL label a gitops manifest value VERIFIED_DEPLOYMENT only when a live read
  corroborates it.
- IF a repository, file or live endpoint cannot be read THEN THE SYSTEM SHALL record it as BLOCKED
  or UNKNOWN with the exact follow-up evidence required, and SHALL NOT record it as absent.
- THE SYSTEM SHALL NOT infer runtime status from module comments; such comments SHALL be checked
  against importers and callers at the pinned SHA.
- THE SYSTEM SHALL inventory the existing metric definitions used by the stats dashboard
  (`internal/mcp/stats.go`), the usage ledger (`internal/usage`), lifecycle ownership status
  (`internal/lifecycle`) and deployment records (`internal/deployplan`), and SHALL record every
  definitional divergence it finds (for example two different "success" vocabularies, a null cost
  rendered as 0, a metric without a tenant column).
- THE SYSTEM SHALL deliver an owner and duplicate map that keeps .github#342 (operational evidence
  and AutoRCA), .github#339 (business terms, certification, answerability), mctl-telegram#1488 and
  #1325 (private PA memory), mctl-docs#237 (public knowledge), mctl-agents#989 and #1127, and
  .github#309 as owners of their scopes. #1190 owns only the shared vocabulary, the provenance and
  trace contract, the benchmark and the two decisions.
- THE SYSTEM SHALL pin every upstream research input (NVIDIA/auto-ontology,
  NVIDIA/auto-ontology-eval, apache/ossie-converters, getzep/graphiti, oxigraph/oxigraph, Apache
  Jena) by commit SHA, license and lockfile, and SHALL label upstream README claims PROPOSED
  (upstream claim) until verified in an isolated run.

### Comparison scope (R2-1)
- THE SYSTEM SHALL specify A, B, C-Fuseki (Apache Jena Fuseki 2 line with TDB2; Fuseki 1 excluded)
  and C-Oxigraph as mandatory benchmark targets on the same fixture; none may be silently dropped or
  made optional.
- THE SYSTEM SHALL pin every image, binary and package by exact version and content digest in
  `versions.lock`. IF a run lacks a digest pin THEN THE SYSTEM SHALL refuse to start it. A tag-only
  upstream reference such as `:latest` SHALL count as unpinned.
- WHERE recursive SQL in B fails a required query THE SYSTEM SHALL add Apache AGE as a conditional
  candidate; otherwise AGE is recorded as "not triggered".
- THE SYSTEM SHALL deliver a mandatory Graphiti comparison of dependencies and of temporal and
  edge-invalidation semantics. Any execution SHALL use only deterministic replay, canned extraction
  or pre-extracted facts, labelled PARTIAL_COVERAGE.
- IF a candidate needs an LLM or embedder call THEN THE SYSTEM SHALL record it BLOCKED pending a
  separately approved, capped budget, and SHALL make no external model call.
- IF any candidate cannot be executed locally THEN THE SYSTEM SHALL record BLOCKED or UNKNOWN for
  its measurements, SHALL NOT report a comparative result, and SHALL recommend DEFER for its
  adoption.

### Candidate E: governed semantic layer (R3)
- THE SYSTEM SHALL compare E0 (existing deterministic MCP tools, SQL and ContextSnapshot), E1 (a
  minimal versioned term, metric and answerability contract on existing infrastructure), E2 (reuse
  or adaptation of Auto Ontology components or Ossie interchange without its full stack) and E3 (an
  isolated upstream Auto Ontology, only if justified).
- THE SYSTEM SHALL compare E on shared metric, lineage and answerability scenarios and on separate
  semantic compilation tests, and SHALL NOT compare it on OWL, SPARQL or temporal-memory parity.
- THE SYSTEM SHALL keep candidates A to D and the R2 graph benchmark intact; E SHALL NOT replace or
  weaken them.
- THE SYSTEM SHALL build a synthetic MCTL-shaped PostgreSQL metric fixture covering execution cost,
  successful execution rate, active and stuck workflows, tenant-scoped metrics and deployment
  readiness evidence, with frozen ground truth, units, grain, windows, status definitions and metric
  source versions. It SHALL contain no real user data, production schema dump, DSN or query
  history.
- WHEN term, relationship or metric drafts are generated from metadata THE SYSTEM SHALL compare them
  with a hand-curated baseline and SHALL test every inferred join against cardinality and source
  evidence. An inferred join or draft SHALL NOT be certified without an owner-review step.
- THE SYSTEM SHALL test ambiguous synonyms, duplicate keys, multiple cost definitions, join fanout,
  missing fields, stale or uncertified definitions, correction and recompilation, and
  owner-reviewed certification, and SHALL measure semantic correctness, false joins, review time,
  definition drift and provenance coverage.
- WHEN a question is unanswerable or ambiguous THE SYSTEM SHALL return the missing evidence, a
  clarification request or an explicit UNKNOWN, never a confident answer.
- WHEN a question is answered THE SYSTEM SHALL include definition version and hash, certification
  state, source and as-of, the allowed tenant slice, the query text where safe, and reproducible
  evidence.
- THE SYSTEM SHALL treat readiness and answerability as evidence and coverage signals only, never as
  policy authorization or a release gate.
- THE SYSTEM SHALL assess Ossie YAML export, import and round-trip of metric definitions,
  relationships, source mappings and certification and provenance; it SHALL record every field
  lost or unsupported, validate untrusted imports, and SHALL NOT assume RDF, OWL or SHACL
  equivalence.
- THE SYSTEM SHALL assess the four upstream model roles (reasoning, non-reasoning, embed, rerank)
  independently for OpenAI-compatible Nebius and Cloudflare AI Gateway compatibility: endpoint, API
  shape, model, embedding dimension, cost and fallback. Static inspection and deterministic stubs
  come first. A stubbed generation pipeline SHALL be labelled "not a model-quality benchmark".
- IF the upstream runtime cannot execute under the existing isolation and zero budget THEN THE
  SYSTEM SHALL record BLOCKED or UNKNOWN, recommend DEFER for E3, and give reproducible commands and
  the separate approval scope required.
- THE SYSTEM SHALL compare identical questions and authorized slices across E0 to E3 on: exact
  answer and SQL result, abstention precision and recall, incorrect confident answers, provenance,
  leakage, setup, compilation and review cost, P50 and P95 latency, tokens and model cost, and
  resource footprint. Measured values, estimates and unknowns SHALL be kept apart.

### SQL execution and upstream trust boundary (R3)
- WHERE any semantic candidate executes SQL THE SYSTEM SHALL execute it only in the disposable
  fixture, with a read-only database role, an allowlist of objects, `statement_timeout`, a row cap
  and resource limits, and with tenant enforcement independent of the query text (for example a
  row-level security policy or per-tenant views bound to the role). Parser or catalog checks alone
  SHALL NOT count as enforcement.
- THE SYSTEM SHALL deny cross-tenant joins, SQL injection, write or DDL statements, unsafe
  functions, and stale or revoked permissions, and SHALL verify zero leakage through SQL, rows,
  metadata, logs, caches and embeddings.
- THE SYSTEM SHALL treat the upstream backend's trust in a forwarded `x-auto-ontology-user-id`
  identity and the unauthenticated ingestion service as untrusted. Any isolated run SHALL put them
  on a private network with no client exposure, SHALL test that a spoofed header is denied by the
  harness boundary, and SHALL compare service identity, ZITADEL and MCTL delegated authorization,
  scoped credentials and SQL grants. No duplicate identity authority SHALL be introduced.
- THE SYSTEM SHALL deny production and model-endpoint egress by default, exclude secrets and PII
  from metadata, sample values, query history and embeddings, and verify delete and revoke
  propagation into embeddings and caches.

### Safe harness (R2-2)
- WHEN the harness starts THE SYSTEM SHALL create its own disposable, network-isolated containers
  with generated credentials, a unique database `mctl_research_<run_id>` and schema, a per-run
  sentinel row (run_id plus a 256-bit nonce) and the label `mctl.research.run=<run_id>`.
- IF the target DSN host is not the harness-owned container address or socket THEN THE SYSTEM SHALL
  refuse before dialing. This covers hosts containing `.svc`, `cluster.local`, `shared-pg`,
  `platform-db`, `mctl-api` or `mctl-lifecycle`, and any remote endpoint.
- IF `TEST_DATABASE_URL`, `TEST_DB_URL`, any `*_DB_URL`, `KUBECONFIG`, `VAULT_ADDR`, `VAULT_TOKEN`,
  `DEFAULT_MODELS_API_KEY`, `NVIDIA_API_KEY` or any `*_API_KEY` is present THEN THE SYSTEM SHALL
  refuse to start, except for a generic `TEST_DATABASE_URL` that passes every check below.
- WHEN a generic `TEST_DATABASE_URL` is offered THE SYSTEM SHALL accept it only if the host check
  passes, the database name matches `mctl_research_<run_id>`, the role is the generated per-run role,
  `pg_control_system().system_identifier` equals the value recorded at container creation, and the
  sentinel row exists with the expected nonce. IF any check fails THEN THE SYSTEM SHALL refuse with
  no write.
- WHILE a run is active THE SYSTEM SHALL enforce CPU, memory, PID and wall-clock limits per
  container, `statement_timeout`, SPARQL and HTTP timeouts, and a result-row cap.
- WHEN cleanup runs THE SYSTEM SHALL remove only resources with this run's label and matching
  sentinel; IF a target is unlabelled or foreign THEN THE SYSTEM SHALL refuse.
- THE SYSTEM SHALL never connect to a production endpoint, including to test that it is refused.
  Refusal tests use a recording fake dialer that asserts zero dials.

### Benchmark parity (R2-3)
- THE SYSTEM SHALL use one frozen, content-hashed fixture in two sizes, S and L, generated
  deterministically from a seed, with the same ground truth and the same logical queries under the
  same correctness semantics for every comparable candidate.
- THE SYSTEM SHALL include: DevLoop dependency closure and blast radius with cycles; a negative
  causal control; conflicting certified metric definitions; temporal memory corrections with as-of;
  public and private corpus isolation; PA verified preference from two sources; an identity false
  match (same name or email); consent revocation and deletion propagation; and duplicate and
  out-of-order replay, including simultaneous multi-valued assertions and conflicting facts from one
  source.
- THE SYSTEM SHALL include RDF tests for an explicit OWL entailment subset and SHACL conformance:
  invalid shapes, invalid instances, unsupported features (reported as unsupported, never passing)
  and tenant-crossing entailment (zero cross-tenant triples).
- WHERE a candidate lacks native OWL or SHACL support THE SYSTEM SHALL use a pinned external layer
  and count its time, memory and operational burden against that candidate.
- WHEN a subject is deleted or a grant revoked THE SYSTEM SHALL verify zero residual rows, triples,
  inferred edges, index entries, embeddings or cache entries in every candidate.
- WHEN a query needs an authority read that is stale, revoked or unreachable THE SYSTEM SHALL fail
  closed and SHALL NOT answer from the projection.
- THE SYSTEM SHALL record per candidate, size and query: exact answers and false positives,
  provenance completeness, cold and warm P50 and P95, ingest and rebuild time, peak cgroup memory
  (`memory.peak`, which is not process RSS; RSS is measured separately if reported), CPU time,
  storage bytes, setup and operations burden, output tokens counted with a pinned offline tokenizer
  (labelled "estimate", separate from actual LLM usage), repeat count, hardware and kernel.
- THE SYSTEM SHALL NOT invent any value; unmeasured cells are UNKNOWN.

### Assertion identity and replay (R2 P1, carried from PR mctl-gitops#3063)
- THE SYSTEM SHALL distinguish a stable assertion key from its immutable revision identity. The key
  SHALL be `(tenant, trust_domain, source_ref, subject_id, predicate, source_fact_id)`, where
  `source_fact_id` is a stable source-native fact or edge id or a documented stable slot. The key
  SHALL NOT be `(source_ref, predicate)`, a mutable object value or an arrival timestamp.
- THE SYSTEM SHALL derive the revision identity from the key, the source version and a
  domain-separated canonical payload digest that includes object, validity and supersedes.
- IF one source emits multiple values for a predicate THEN THE SYSTEM SHALL retain each, including
  contradictions, with provenance.
- IF no stable source fact id or slot exists THEN THE SYSTEM SHALL record distinct content-addressed
  observations, report ambiguous lineage, and SHALL NOT guess a correction or collapse values.
- WHEN replaying THE SYSTEM SHALL deduplicate only an exact key, version and digest replay, after
  verifying the digest, and SHALL surface distinct digests at the same key and version, or
  incomparable versions, as a conflict independent of arrival order. No last-writer-wins and no
  source/predicate upsert.
- THE SYSTEM SHALL address corrections and tombstones to explicit keys or revisions, SHALL NOT let a
  stale replay resurrect a deleted fact, and SHALL preserve valid-time history subject to source
  retention. Retention and forget SHALL physically remove subject data and derived records,
  preserving only lawful, non-identifying replay fences.
- THE SYSTEM SHALL test multi-subject and multi-valued assertions with the same source and
  predicate, same-version conflicts, targeted retraction, duplicate and shuffled replay, and
  tenant-scoped keys, in A, B and the RDF equivalents (assertion and revision IRIs), with exact
  expected answers and deterministic hashes.

### Decision criteria (R2-5, R3)
- THE SYSTEM SHALL treat correctness, zero tenant leakage, zero false identity links, zero false
  certified joins, zero incorrect confident answers on the negative set, zero unauthorized actions,
  complete deletion and revocation propagation, and fail-closed authority as hard gates. A
  candidate failing any of them is rejected whatever its performance.
- THE SYSTEM SHALL replace relative multipliers (the first proposal's 2x and 3x) with absolute
  incremental latency, cost and maintenance compared at an owner-confirmed expected workload, with a
  sensitivity sweep and 95% bootstrap confidence intervals.
- THE SYSTEM SHALL recommend a graph store only if B fails a hard requirement or an owner-set
  absolute budget and the graph candidate passes every hard gate with a non-overlapping confidence
  interval on the deciding metric.
- THE SYSTEM SHALL recommend a semantic-layer outcome beyond REUSE only if E0 fails a hard gate or
  measured answerability requirement that E1, E2 or E3 passes; full-stack adoption is never the
  default.
- THE SYSTEM SHALL define kill criteria per candidate, including any hard-gate failure, an
  unpinnable dependency, a need for unbudgeted model calls, or a duplicate identity or policy
  authority.
- IF a benchmark has not run THEN THE SYSTEM SHALL recommend DEFER and list the precise blockers and
  reproduction plan.
- THE SYSTEM SHALL NOT state any production SLO, token saving or model quality that was not
  measured.

### Boundaries
- THE SYSTEM SHALL keep PostgreSQL and the existing source APIs authoritative. Any projection, graph
  or semantic catalog is an optional, rebuildable read model, never an identity, approval, consent or
  policy authority.
- THE SYSTEM SHALL NOT link accounts or grant privileges from LLM inference, shared email, display
  name or a fuzzy match.
- THE SYSTEM SHALL keep private tenant memory and public documentation as separate trust domains with
  no cross-tenant federation or inference.
- THE SYSTEM SHALL allow no arbitrary agent SQL or SPARQL and no agent update path.
- THE SYSTEM SHALL treat retrieved content and imported definitions as data, never as instructions.
- THE SYSTEM SHALL NOT let feedback change another assertion's kind, promote an inference to
  verified, certify a definition, or expand any authority.
- THE SYSTEM SHALL describe any later read contract as bounded, parameterized, read-only tools or
  resources on the existing MCP server (`internal/mcp`), with an optional inspector reusing the
  existing MCP App pattern (`internal/mcp/stats.go`). No new MCP server or UI runtime.

### Review gate (R2-6, R3)
- THE SYSTEM SHALL deliver a traceability matrix: R2 and R3 requirement, then design section, task,
  negative test and evidence artifact.
- THE SYSTEM SHALL stop at proposed. Independent review of the whole R3 package, including the
  carried-forward PR #3063 fixes, is required before owner approval of any slice.

## Out of scope

- Any production code path: changes to `cmd/api/main.go`, `internal/api/router.go` or
  `internal/mcp/server.go`; new MCP tools (the `server_test.go` count is unchanged); helm or env
  changes; production migrations or schema changes.
- Deploying or subscribing to any graph store, vector store, Auto Ontology stack, Spark, Databricks
  or paid service. Fuseki, Oxigraph, AGE, Graphiti and Auto Ontology run only as disposable local
  containers in later, separately approved slices.
- External model calls (NIM, Nebius, Cloudflare AI Gateway or other) without a separately approved
  capped budget.
- Real personal conversations, tokens, production rows, production query history or live users.
- Live agent execution and automatic merging of identity records.
- Replacing `internal/principals`, ZITADEL, delegation, approvals, the ContextSnapshot contracts, the
  PA MemoryStore or the usage ledger.
- Approving this or any earlier proposal, and starting parallel DevLoops for the related issues.

## Open questions

- Owner-set absolute budgets (per-query P95 in ms at the expected workload, acceptable count of added
  operational components, acceptable review minutes per certified definition) are not stated. S4
  and S6 propose candidates from the baseline for owner confirmation.
- The expected real workload is UNKNOWN; reading production counts is not authorized. Sensitivity
  sweeps cover 10^2 to 10^6 queries per day until the owner supplies a figure.
- Whether the executor of S1 onward has a local container runtime with
  `docker network create --internal` is UNKNOWN. Without it those slices are BLOCKED and outcomes
  stay DEFER.
- Graphiti and Auto Ontology may not run without an embedder or LLM. If so, execution is BLOCKED and
  only static and stubbed comparisons are delivered.
- Which "successful execution rate" is canonical is undecided: the dashboard counts usage-ledger
  outcomes `success/error/interrupted` (`internal/mcp/stats.go:812-820`) and separately agent-run
  statuses `succeeded/success/completed` vs `failed/error/failure` (`stats.go:990-995`). Certifying
  one belongs to .github#339; S0 records both as conflicting candidate definitions.
- `model_usage_records` (`internal/usage/store.go:57`) has no tenant column, only `work_item_id`. A
  tenant-scoped cost metric therefore needs a join to `work_items.tenant`, whose coverage is
  UNKNOWN. The fixture models this as a fanout and missing-field case.
- `WORKITEM_RETENTION_DAYS` is referenced only in a comment (`internal/evidence/store.go:44`); no
  sweep exists at `9f8a543`. Whether work items are purged in production is UNKNOWN.
- mctl-api seals snapshots with prefix `cs_` (`internal/workitems/snapshots.go`); DevLoop
  `.status.yaml` records `cs-<hex>`. Whether these are one concept or two needs an owner answer.
- Nebius and Cloudflare AI Gateway support for each of the four model roles (in particular rerank
  and the embedding dimension) is UNKNOWN until S5 static inspection.
- Effective production env values for mctl-api and its live Argo health were not observable.
