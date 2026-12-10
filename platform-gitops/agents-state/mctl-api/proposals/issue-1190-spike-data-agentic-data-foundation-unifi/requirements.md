# Agentic data foundation, unified knowledge graph and governed semantic layer: R4.1 research decision package (spike, research only)

## Context

Issue mctlhq/mctl-api#1190 is the umbrella research spike (P2). It asks whether MCTL needs a shared,
provenance-aware, agent-ready data contract and a bounded read model across the Personal Assistant
(PA), the Knowledge Platform, DevLoop and the operational agents, or whether the existing
authoritative PostgreSQL stores and APIs with on-demand joins already suffice. The graph answer is
one of REUSE_EXISTING_APIS, BOUNDED_POSTGRES_READ_MODEL, TARGETED_GRAPH_PILOT or DEFER. The
semantic-layer answer is one of REUSE, ADAPT_COMPONENTS, ISOLATED_PILOT or DEFER. Both must rest on
evidence. The issue authorizes no implementation, production schema change, new service or
database, paid vendor, live agent execution, real-data ingestion or external model call.

This is revision R4. It supersedes R3 (commit `f87e69b0`, artifact
`sha256:ff2b42d1...b71`, on HOLD) as one whole package. It keeps every R2 and R3 hard gate, the R2
assertion identity and replay corrections and the measurement correction from PR
mctlhq/mctl-gitops#3063, the S0 documentation-only grant, and DEFER for adoption until there is
measured evidence. It adds the seven R4 P2 corrections (R4-P2-01 to R4-P2-07) and the five R4 P3
corrections (R4-P3-01 to R4-P3-05) from the external technical reviews on PR mctl-gitops#3068.
Those reviews are not formal proposal receipts, and nothing here claims they have passed. The
implementer grant for this proposal, if the owner approves it, covers Slice S0 only. Every later
slice needs its own proposal and approval.


**R4.1 amendment (drafted by ChatGPT, owner GO_AMEND_R4.1).** Base R4 3f336aa73559008c6d420ef54ed93078750bf234; R3 normative text restored from f87e69b0d5bc61e1ade2309c66990ab7efe21548. Prior versions are provenance, not normative dependencies. Carried to main on 2026-12-10 by owner decision, together with fixes for the six P3 findings from the review of mctl-gitops#3128. Only the three proposal digest documents change; .status.yaml remains the historical R4 investigator record, not the provenance or approval of R4.1, and the proposal stays `proposed`. Landing this text is not a grant: no new grant or formal receipt exists for it. S0 documentation only; S1+ separately approved; no production data/runtime, external model calls or paid experiments; all tests PLANNED and results UNMEASURED; graph and semantic DEFER.

## User stories

- AS the platform owner I WANT a pinned inventory of authoritative entities, identities, events,
  consent, decisions, outcomes, memory sources and metric definitions across mctl-api, mctl-agents,
  mctl-telegram, mctl-docs, .github and mctl-gitops SO THAT any read model or semantic layer reuses
  existing authority instead of duplicating it.
- AS the platform owner I WANT A, B, C-Fuseki and C-Oxigraph measured on identical frozen data, a
  Graphiti semantics comparison, and E0-as-is, E0-corrected and E1 to E3 compared on one metric
  ground truth, with applicability declared per query SO THAT adoption decisions rest on
  like-for-like measurements and are not circular.
- AS a security reviewer I WANT tenant isolation bound to the authenticated database identity, a
  harness-owned read-only query surface, segregated per-tenant upstream instances, and a harness
  that refuses any non-disposable endpoint by resolved address SO THAT research can never touch
  production or leak across tenants, even under adversarial SQL.
- AS a privacy reviewer I WANT forget and replay fences that retain no subject-derived residue, and
  logical deletion reported separately from physical media eradication SO THAT nobody claims an
  erasure that was not demonstrated.
- AS a PA and DevLoop maintainer I WANT a vocabulary with a stable assertion key, an immutable
  revision identity and a separate, explicitly ambiguous unkeyed observation namespace SO THAT agent
  context can be explained, corrected and deleted without merging or losing facts.
- AS an independent reviewer I WANT an R4 traceability matrix from each R2, R3 and R4 item to
  requirement, design, task, negative test and expected evidence SO THAT I can review the exact R4
  revision as a whole.

## Acceptance criteria (EARS)

### Inventory and audit (R2-4, R3, R4-P3-02, R4-P3-04)
- WHEN the S0 package is delivered THE SYSTEM SHALL contain a source-linked inventory in which every
  row carries a pinned commit SHA and exactly one label: VERIFIED_CODE, DESIRED_STATE (manifest),
  VERIFIED_DEPLOYMENT, PROPOSED, UNKNOWN or BLOCKED.
- THE SYSTEM SHALL label a gitops manifest value VERIFIED_DEPLOYMENT only when a live read
  corroborates it.
- IF a repository, file or live endpoint cannot be read THEN THE SYSTEM SHALL record it as BLOCKED
  or UNKNOWN with the exact follow-up evidence required, and SHALL NOT record it as absent.
- THE SYSTEM SHALL NOT infer runtime status from module comments. Such comments SHALL be checked
  against importers and callers at the pinned SHA.
- THE SYSTEM SHALL inventory the metric definitions in the stats dashboard
  (`internal/mcp/stats.go`), the usage ledger (`internal/usage`), lifecycle ownership status
  (`internal/lifecycle`) and deployment records (`internal/deployplan`), and SHALL record each
  definitional divergence it finds.
- THE SYSTEM SHALL deliver an owner and duplicate map that keeps .github#342, .github#339,
  mctl-telegram#1488 and #1325, mctl-docs#237, mctl-agents#989 and #1127, and .github#309 as owners
  of their scopes. #1190 owns only the shared vocabulary, the provenance and trace contract, the
  benchmark and the two decisions.
- THE SYSTEM SHALL pin every upstream input (NVIDIA/auto-ontology, NVIDIA/auto-ontology-eval,
  apache/ossie-converters, getzep/graphiti, oxigraph/oxigraph and apache/jena) by commit SHA,
  license, and lockfile presence and path. Where applicable it SHALL also record the release version
  and image digest. A value that has not been observed SHALL be recorded UNKNOWN, never filled in.
- THE SYSTEM SHALL label every upstream README or documentation claim PROPOSED (upstream claim)
  until an isolated run verifies it.
- THE SYSTEM SHALL label every snapshot or observation reference either as the R4 sealed snapshot
  recorded in this proposal's `.status.yaml` or explicitly as HISTORICAL (R2 or R3). It SHALL
  present no R2 or R3 observation as current state.

### Comparison scope (R2-1)
- THE SYSTEM SHALL specify A, B, C-Fuseki (Apache Jena Fuseki 2 with TDB2; Fuseki 1 excluded) and
  C-Oxigraph as mandatory benchmark targets on the same fixture. None may be dropped silently or made
  optional.
- THE SYSTEM SHALL pin every image, binary and package by exact version and content digest in
  `versions.lock`. IF a run lacks a digest pin THEN THE SYSTEM SHALL refuse to start it. A tag-only
  reference such as `:latest` SHALL count as unpinned.
- WHERE recursive SQL in B fails a required query THE SYSTEM SHALL add Apache AGE as a conditional
  candidate. Otherwise AGE SHALL be recorded as "not triggered".
- THE SYSTEM SHALL deliver a mandatory Graphiti comparison of dependencies and of temporal and
  edge-invalidation semantics. Any execution SHALL use only deterministic replay, canned extraction
  or pre-extracted facts, and SHALL be labelled PARTIAL_COVERAGE.
- IF a candidate needs an LLM or embedder call THEN THE SYSTEM SHALL record it BLOCKED pending a
  separately approved, capped budget, and SHALL make no external model call.
- IF a candidate cannot be executed locally THEN THE SYSTEM SHALL record BLOCKED or UNKNOWN for its
  measurements, SHALL NOT report a comparative result for it, and SHALL recommend DEFER for its
  adoption.

### Applicability (R4-P2-07)
- THE SYSTEM SHALL declare, for every (candidate, query) pair, one of APPLICABLE or
  NOT_APPLICABLE(reason). Any missing capability SHALL be recorded separately as a CAPABILITY_GAP
  row.
- WHERE a candidate has no authoritative store for a query's domain (for example candidate A on
  Q4 to Q7: there is no certified metric-definition store, the PA MemoryStore is a no-op, the public
  docs corpus is outside mctl-api, and there is no PA preference store) THE SYSTEM SHALL mark the
  query NOT_APPLICABLE for that candidate. It SHALL count it neither as a hard-gate failure nor as
  a PASS.
- THE SYSTEM SHALL compare candidates on the set of queries applicable to all of them, and SHALL
  report unsupported use cases in a separate table.
- A CAPABILITY_GAP SHALL NOT alone select adoption. Owners SHALL confirm required cases and budgets before measurement; missing required incumbent capability prevents REUSE, evaluate applicable alternatives or DEFER. Replacement requires demonstrated coverage and measured gates/budgets.

### Candidate E: governed semantic layer (R3, R4-P2-06)
- THE SYSTEM SHALL compare these variants: E0-as-is (the existing deterministic MCP tools, SQL and
  ContextSnapshot, unchanged); E0c (E0 minimally corrected: no other change than the documented
  null-to-zero, stuck/dead grouping and grain-labelling fixes); E1 (a minimal versioned term, metric
  and answerability contract on existing infrastructure); E2 (Auto Ontology components or Ossie
  interchange, adapted without the full stack); E3 (an isolated upstream Auto Ontology, only if
  justified).
- THE SYSTEM SHALL document the E0-as-is behaviour with source evidence: null `calculated_cost`
  rendered as 0 (`stats.go:870`, `floatOr0` at `stats.go:2119`); `stuck`, `dead` and
  `handoff-stalled` grouped into one list (`stats.go:1194`); and two success vocabularies of
  different grain (`stats.go:812-820` and `stats.go:990-995`).
- THE SYSTEM SHALL evaluate E0-as-is, E0c, E1, E2 and E3 against the same frozen metric ground truth.
- THE SYSTEM SHALL NOT select ADAPT_COMPONENTS on the strength of gaps that E0c closes. ADAPT_COMPONENTS
  requires E1/E2 to demonstrate coverage of a required use case E0c fails or lacks, plus measured gates/budgets. E0c never adds tenant capability.
- THE SYSTEM SHALL compare E on shared metric, lineage and answerability scenarios and on separate
  semantic compilation tests. It SHALL NOT compare E on OWL, SPARQL or temporal-memory parity.
- THE SYSTEM SHALL build a synthetic MCTL-shaped PostgreSQL metric fixture covering execution cost,
  successful execution rate, active and stuck workflows, tenant-scoped metrics and deployment
  readiness evidence. Ground truth, units, grain, windows, status definitions and metric source
  versions SHALL be frozen. The fixture SHALL contain no real user data, production schema dump, DSN
  or query history.
- WHEN term, relationship or metric drafts are generated from metadata THE SYSTEM SHALL compare them
  with a hand-curated baseline and SHALL test every inferred join against cardinality and source
  evidence. No inferred join or draft SHALL be certified without an owner-review step.
- THE SYSTEM SHALL test ambiguous synonyms, duplicate keys, multiple cost definitions, join fanout,
  missing fields, stale or uncertified definitions, correction and recompilation, and
  owner-reviewed certification. It SHALL measure semantic correctness, false joins, review time,
  definition drift and provenance coverage.
- WHEN a question is unanswerable or ambiguous THE SYSTEM SHALL return the missing evidence, a
  clarification request or an explicit UNKNOWN, never a confident answer.
- WHEN a question is answered THE SYSTEM SHALL include the definition version and hash, the
  certification state, the source and as-of time, the allowed tenant slice, the query text where
  safe, and reproducible evidence.
- THE SYSTEM SHALL treat readiness and answerability as evidence and coverage signals only, never as
  a policy authorization or a release gate.
- THE SYSTEM SHALL assess Ossie YAML export, import and round-trip. It SHALL record every field that
  is lost or unsupported, validate untrusted imports, and SHALL NOT assume RDF, OWL or SHACL
  equivalence.
- THE SYSTEM SHALL assess the four upstream model roles (reasoning, non-reasoning, embed and rerank)
  independently for compatibility with OpenAI-compatible Nebius and Cloudflare AI Gateway: endpoint,
  API shape, model, embedding dimension, cost and fallback. Static inspection and deterministic
  stubs SHALL come first. A stubbed pipeline SHALL be labelled "not a model-quality benchmark".
- IF the upstream runtime cannot execute under the existing isolation and zero budget THEN THE
  SYSTEM SHALL record BLOCKED or UNKNOWN, recommend DEFER for E3, and give reproducible commands and
  the separate approval scope required.
- THE SYSTEM SHALL compare identical questions and authorized slices on: exact answer and SQL
  result; abstention precision and recall; incorrect confident answers; provenance; leakage; setup,
  compilation and review cost; P50 and P95 latency; tokens and model cost; and resource footprint.
  Measured values, estimates and unknowns SHALL be kept apart.

### Unattributed usage records (R4-P2-02)
- THE SYSTEM SHALL classify every `model_usage_records`-shaped row whose `work_item_id` is empty,
  names no existing work item, or whose tenant join cannot be verified as UNATTRIBUTED.
- THE SYSTEM SHALL treat UNATTRIBUTED rows as global and admin-only, matching the existing
  admin-only ledger read (`internal/api/handlers_usage.go:99-110`).
- WHEN a full-ledger tenant cost question is asked THE SYSTEM SHALL return uniform UNKNOWN for all windows until an owner-authorized tenant-local completeness contract exists. No global flag, timing, count or amount hint. A distinct verified-attributed-only metric may report own-tenant rows, fixed scope label, never a full-ledger total. N15 paired fixtures and adaptive windows test noninterference.
- THE SYSTEM SHALL test orphan, empty, mismatched-tenant and cross-tenant join cases in M1, M10 and
  N15.

### SQL execution boundary (R3, R4-P2-01)
- WHERE any semantic candidate executes SQL THE SYSTEM SHALL execute it only in the disposable
  fixture database.
- THE SYSTEM SHALL bind tenancy to the authenticated database identity: one generated login role per
  (run, tenant). The role SHALL be NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOBYPASSRLS and NOINHERIT,
  SHALL have no `pg_auth_members` row in either direction, and SHALL own no object.
- THE SYSTEM SHALL NOT use any user-mutable setting (a GUC, `SET`, `set_config` or
  `current_setting`) as tenant authority.
- THE SYSTEM SHALL use PostgreSQL 15+ invoker views over enumerated RLS-protected safe fixture relations. Constant per-authenticated-role policies, session_user/current_user equality, FORCE RLS and NOLOGIN owner; explicit global admin policy only for distinct admin reader. No role lookup/GUC. SELECT on required safe base columns is permitted and tenant-filtered; raw sources/admin-only data ungranted to tenants. Owner materializes verified usage attribution via work_items; unverified rows admin-only. Test exact grants and parser bypass; no non-invoker/SECURITY DEFINER fallback.
- WHEN the SQL boundary starts THE SYSTEM SHALL verify these properties from the catalog before the
  first query. The checks follow the precedent of `proveRole` in `internal/glovo/control/prove.go`.
  IF any check fails THEN THE SYSTEM SHALL refuse to run queries.
- THE SYSTEM SHALL have the harness own `BEGIN READ ONLY`, a client-side deadline with
  cancellation, the row cap and the resource limits. Role defaults such as
  `default_transaction_read_only` SHALL NOT be relied on as enforcement.
- THE SYSTEM SHALL accept only queries from an allowlisted surface: parameterized templates compiled
  from definitions, as single statements over the extended protocol.
- THE SYSTEM SHALL reject multi-statements, `SET`, `RESET`, `SET ROLE`, `SET SESSION
  AUTHORIZATION`, `set_config`, `pg_sleep`, unsafe or file, network and large-object functions,
  locking clauses, sequence mutation, advisory locks, writes and DDL, including SELECT forms of any
  of these.
- Parser or catalog checks alone SHALL NOT count as enforcement.
- THE SYSTEM SHALL test adversarial SQL, unauthorized views and functions, and direct access to
  source tables (H11, H12, N15).

### Upstream isolation and trust boundary (R3, R4-P2-03, R4-P3-01)
- THE SYSTEM SHALL treat the upstream backend's trust in a forwarded `x-auto-ontology-user-id` and
  the unauthenticated ingestion service as untrusted.
- THE SYSTEM SHALL compare service identity, ZITADEL and MCTL delegated authorization, scoped
  credentials and SQL grants. It SHALL introduce no duplicate identity authority.
- BEFORE any multi-tenant claim for E2 or E3 THE SYSTEM SHALL run one segregated instance per tenant.
  Each instance has its own catalog database, embeddings, sample values, query history, caches,
  source credentials and internal network. There SHALL be no shared unfiltered ingestion and no
  cross-tenant model context.
- IF upstream cannot be run segregated, or cannot enforce isolation, THEN THE SYSTEM SHALL record
  SINGLE_TENANT_SYNTHETIC_ONLY or DEFER, never PASS, for multi-tenant use.
- THE SYSTEM SHALL test `search_terms`, `get_term`, `check_answerable` and `ask_question` for
  cross-tenant leakage through answers, sample values, metadata and embeddings. It SHALL also test
  spoofed internal headers and direct backend and ingestion access, and SHALL show denial (N16,
  N19).
- WHERE E3 runs with stubbed model roles THE SYSTEM SHALL accept only stub API keys minted by the
  harness, carrying a recognizable per-run prefix, for each of the four roles. It SHALL refuse to
  start if any inherited or non-harness `*_API_KEY`, `DEFAULT_MODELS_*` or `NVIDIA_API_KEY` value is
  present, and SHALL deny external egress (H13, N17).
- THE SYSTEM SHALL exclude secrets and PII from metadata, sample values, query history and
  embeddings.

### Safe harness (R2-2, R4-P3-03)
- WHEN the harness starts THE SYSTEM SHALL create its own disposable containers on an internal
  network, with generated credentials, a unique database `mctl_research_<run_id>`, a per-run sentinel
  (run id plus a 256-bit nonce) and the label `mctl.research.run=<run_id>`.
- THE SYSTEM SHALL use resolved-address equality as the primary endpoint control. A target is
  allowed only if it resolves once to exactly the address that `docker inspect` reports for a
  harness-owned container with this run's label. The harness SHALL then dial that literal address.
  After connecting, `inet_server_addr()` (or the protocol equivalent) and the sentinel SHALL match.
- THE SYSTEM SHALL reject DNS rebinding (a second resolution that differs), HTTP redirects,
  cluster-service IPs, remote addresses, and alternate IP encodings (decimal, octal, hex,
  IPv4-mapped IPv6, zero-padded).
- THE SYSTEM SHALL apply the hostname denylist (`.svc`, `cluster.local`, `shared-pg`, `platform-db`,
  `mctl-api`, `mctl-lifecycle`) and private-range checks as defense in depth only.
- IF `TEST_DATABASE_URL`, `TEST_DB_URL`, any `*_DB_URL`, `KUBECONFIG`, `VAULT_ADDR`, `VAULT_TOKEN`,
  `DEFAULT_MODELS_API_KEY`, `NVIDIA_API_KEY`, `DOCKER_HOST`, `DOCKER_CONTEXT`, `DOCKER_TLS*`, `DOCKER_CERT_PATH` or any `*_API_KEY` outside the exact current-run minted set is
  present THEN THE SYSTEM SHALL refuse to start. The one exception is a generic `TEST_DATABASE_URL`
  that passes every address, database name, role, `system_identifier` and sentinel check.
- WHILE a run is active THE SYSTEM SHALL enforce per-container CPU, memory, PID and wall-clock
  limits, along with query timeouts and row caps.
- WHEN cleanup runs THE SYSTEM SHALL remove only resources that carry this run's label and a matching
  sentinel.
- THE SYSTEM SHALL never connect to a production endpoint, including to test a refusal. Refusal
  tests SHALL use a recording fake dialer and resolver and assert zero dials.

### Benchmark parity (R2-3)
- THE SYSTEM SHALL use one frozen, content-hashed graph fixture in two sizes, S and L, with the same
  ground truth and logical queries for every applicable candidate.
- THE SYSTEM SHALL include: DevLoop dependency closure and blast radius with cycles; a negative causal
  control; conflicting certified metric definitions; temporal memory corrections with as-of; public
  and private corpus isolation; a PA verified preference from two sources; an identity false match;
  consent revocation and deletion; and duplicate and out-of-order replay.
- THE SYSTEM SHALL include RDF tests RDF-01 to RDF-04: an explicit OWL entailment subset, SHACL
  conformance with invalid shapes and instances, unsupported features reported as unsupported, and
  zero triples entailed across tenants. For RDF-track candidates only, missing native OWL/SHACL requires pinned external layer charged to the candidate. A/B/D non-RDF supplemental tests N/A; shared Q parity retained.
- WHEN a query needs an authority read that is stale, revoked or unreachable THE SYSTEM SHALL fail
  closed.
- THE SYSTEM SHALL record per candidate, size and query: exact answers and false positives;
  provenance completeness; cold and warm P50 and P95; ingest and rebuild time; peak cgroup memory
  (`memory.peak`, which is not process RSS); CPU time; storage bytes; setup and operations burden;
  output tokens from a pinned offline tokenizer, labelled "estimate"; repeat count; hardware; and
  kernel. THE SYSTEM SHALL NOT invent any value.

### Assertion identity, unkeyed observations and replay fences (R2 P1 via PR #3063, R4-P2-04)
- THE SYSTEM SHALL key a stable assertion as `(tenant, trust_domain, source_ref, subject_id,
  predicate, source_fact_id)`, where `source_fact_id` is a stable fact or edge id native to the
  source, or a documented slot proven by Q10a-c/N8 to identify one concurrent fact independently of value/arrival and preserve siblings; otherwise unkeyed. The key SHALL NOT be `(source_ref, predicate)`, a mutable
  object value or an arrival time.
- THE SYSTEM SHALL derive a revision identity from the key, the source version and a domain-separated
  canonical payload digest that covers object, validity and supersedes.
- IF a source has no stable fact id THEN THE SYSTEM SHALL record each distinct payload in a separate
  unkeyed observation namespace, addressed by domain-separated JCS typed framing including tenant/trust/source/payload with subject/predicate, and flag it AMBIGUOUS_LINEAGE. Maintain a subject-to-observation index keyed by (tenant, trust_domain, subject), including object references, and erase its entries across every trust_domain of the tenant on a tenant-wide forget. It SHALL NOT
  infer correction, supersession or merge identity there. Exact byte-identical duplicates SHALL be
  idempotent. Distinct payloads SHALL remain distinct facts.
- WHEN replaying THE SYSTEM SHALL deduplicate only an exact replay of key, version and digest. It
  SHALL surface equal-version divergent revisions and incomparable versions as conflicts. There SHALL
  be no last-writer-wins and no upsert on source and predicate.
- THE SYSTEM SHALL address corrections and tombstones to explicit keys or revisions, and SHALL NOT
  let a stale replay resurrect a deleted fact.
- THE SYSTEM SHALL suspend replay/rebuild on forget until authoritative proof of safe sanitized state including above-floor re-emission and immutable history; floor/epoch alone is not authorization. Threat-model small-source timing and correlation; retain only lawful non-identifying source-wide safety state or fail closed. N20 covers above-floor replay, immutable rebuild, missing proof, restart and expiry.
- IF a keyed fence (for example HMAC of a subject) is proposed THEN THE SYSTEM SHALL threat-model it
  for linkability, low-entropy guessing, key lifecycle, retention and erasure, and SHALL state how
  replay is still denied after the key is deleted. HMAC SHALL NOT be assumed anonymous. Destroying a
  key SHALL NOT silently remove replay protection.
- IF no safe non-identifying fence exists for a source THEN THE SYSTEM SHALL fail closed: it SHALL
  refuse replay and rebuild for that source until a reauthorized authoritative source supplies the
  data.
- Q9 and N4 SHALL demonstrate zero subject-derived residue, and SHALL list separately any retained
  source-level fence that is lawful and genuinely non-identifying.

### Logical versus physical deletion (R4-P2-05)
- THE SYSTEM SHALL report LOGICAL_DELETION (zero visible rows, triples, inferred edges, index entries,
  embeddings and cache entries) separately from PHYSICAL_ERADICATION.
- WHEN physical eradication is tested THE SYSTEM SHALL run the backend-specific reclamation in the
  disposable fixture only, and then run a bounded scan of the media bytes for the per-subject
  sentinel. Reclamation covers PostgreSQL heap and dead tuples, WAL, TDB2 generations, RocksDB SST
  files and tombstones, backups, indexes and caches.
- THE SYSTEM SHALL record storage scope, the compaction, checkpoint and retention settings, and the
  residual limitations. A byte scan SHALL NOT be claimed to prove absence in compressed or encrypted
  media.
- IF eradication is not verified THEN THE SYSTEM SHALL record UNKNOWN or BLOCKED. It SHALL never
  claim physical deletion from zero visible rows.
- THE SYSTEM SHALL NOT run vacuum, WAL or compaction manipulation outside the disposable fixture.

### Decision criteria (R2-5, R3, R4)
- THE SYSTEM SHALL treat the following as hard gates on applicable queries: correctness; zero tenant
  leakage; zero false identity links; zero false certified joins; zero incorrect confident answers;
  zero unauthorized actions; complete logical deletion and revocation propagation; and fail-closed
  authority. Physical eradication SHALL be reported but cannot PASS from absence of evidence.
- THE SYSTEM SHALL compare absolute incremental latency, cost and maintenance at an
  owner-confirmed workload, with a sensitivity sweep and 95% bootstrap confidence intervals. There
  SHALL be no relative multipliers.
- THE SYSTEM SHALL recommend a graph store only if B fails a hard requirement or an owner-set
  absolute budget on an applicable query, and the graph candidate passes every gate with a
  non-overlapping confidence interval on the deciding metric.
- THE SYSTEM SHALL recommend a semantic outcome beyond REUSE only when a required capability is absent/fails in E0c and a later variant demonstrates coverage and measured gates/budgets. REUSE requires all required cases.
- IF a benchmark has not run THEN THE SYSTEM SHALL recommend DEFER and list the blockers and the
  reproduction plan. THE SYSTEM SHALL NOT state any production SLO, token saving or model quality
  that was not measured.

### Boundaries
- THE SYSTEM SHALL keep PostgreSQL and the existing source APIs authoritative. Any projection, graph
  or semantic catalog is an optional, rebuildable read model, never an identity, approval, consent or
  policy authority.
- THE SYSTEM SHALL NOT link accounts or grant privileges from LLM inference, shared email, display
  name or a fuzzy match.
- THE SYSTEM SHALL keep private tenant memory and public documentation as separate trust domains.
- THE SYSTEM SHALL allow no arbitrary agent SQL or SPARQL and no agent update path.
- THE SYSTEM SHALL treat retrieved content and imported definitions as data, never as instructions.
- THE SYSTEM SHALL NOT let feedback promote an inference, certify a definition or expand authority.
- THE SYSTEM SHALL describe any later read contract only as bounded, parameterized, read-only tools or
  resources on the existing MCP server (`internal/mcp`). An optional inspector SHALL reuse the
  existing MCP App pattern (`internal/mcp/stats.go`).

### R4.1 preservation and review binding
- The package SHALL contain full Q1-Q11/Q10a-c, RDF-01..04, M1-M12, field definitions, threat model, kill criteria, measurement protocol, task 5b/5c/7, traceability and negative tests without normative dependency on superseded R3. Verify all R2/R3/R4 requirements retained or explicitly corrected, no widening S0. Unverified source lines/pins remain historical or UNKNOWN until rechecked.
- Canonical proposal digest SHALL reuse mctl-agents orchestrator/proposal_state.py content_digest_of at cbecc067: SHA-256 of ordered requirements.md, design.md, tasks.md, proposed-content.md; for present file UTF-8 name + newline + decimal byte length + newline + raw bytes, absent name + newline + "-" + newline; no invented parallel digest; .status.yaml excluded. Candidate commit and computed digest are technical review subject; active R4 grant is not transferable. An actual independent receipt needs canonical new subject/approval_ref after governed supersession. No fabricated execution.version.
### Review gate (R2-6, R4.1)
- THE SYSTEM SHALL deliver an R4 traceability matrix that maps each R4-P2 and R4-P3 item, and each
  retained R2 and R3 item (including Q10a-c and N8), to requirement, design, task, negative test and
  expected evidence.
- THE SYSTEM SHALL mark every test as PLANNED and every result as UNMEASURED until a later slice runs
  it.
- THE SYSTEM SHALL stop at proposed.
- THE SYSTEM SHALL request a full-document Claude technical review and a full-document Agy technical
  review against the exact R4.1 candidate revision and digest. A diff-only review SHALL NOT satisfy this. No R3/R4 verdict SHALL be reused.
- THE SYSTEM SHALL claim no formal independent PASS until an enrolled independent reviewer has
  recorded a version-bound receipt and the Review Gate is satisfied.
- THE SYSTEM SHALL promote no manual assertion to independent, merge no PR and start no implementer
  while the gate is missing. Systemic producer and live acceptance are tracked in mctl-agents#986 and
  #905.

## Out of scope

- Any production code path: changes to `cmd/api/main.go`, `internal/api/router.go` or
  `internal/mcp/server.go`; new MCP tools (the `server_test.go` count is unchanged); helm or env
  changes; and production migrations or schema changes.
- Fixing the E0 divergences in production. E0c exists only as research code in a later slice; a
  production fix needs its own issue.
- Deploying or subscribing to any graph store, vector store, Auto Ontology stack, Spark, Databricks
  or paid service.
- External model calls without a separately approved capped budget.
- Real personal data, tokens, production rows or query history, and live users.
- Vacuum, WAL, compaction or backup manipulation outside disposable fixtures.
- Replacing `internal/principals`, ZITADEL, delegation, approvals, the ContextSnapshot contracts, the
  PA MemoryStore or the usage ledger.
- Approving this or any earlier proposal, merging PRs, and starting parallel DevLoops.

## Open questions

- Owner-set absolute budgets (P95 ms at the expected workload, the number of operational components,
  review minutes per certified definition) are not stated. S4 and S6 will propose them from the
  baseline for owner confirmation.
- The expected real workload is UNKNOWN. The sweep covers 10^2 to 10^6 queries per day.
- Whether the executor of S1 onward has a local container runtime that supports
  `docker network create --internal` and cgroup v2 is UNKNOWN. Without it, those slices are BLOCKED.
- Whether Oxigraph offers a documented compaction command that reclaims deleted data on disk is
  UNKNOWN at its pinned commit. Until that is verified, its physical-eradication cell defaults to
  UNKNOWN.
- Whether every authoritative source (the work-item event stream, `event_outbox` and gitops
  `.status.yaml`) exposes a monotonic position usable as a source-level replay fence is UNKNOWN.
  Sources without one are designed to fail closed on replay after a forget.
- Which "successful execution rate" is canonical (invocation grain or run grain) is undecided and
  belongs to .github#339.
- `WORKITEM_RETENTION_DAYS` appears only in a comment (`internal/evidence/store.go:44`), and no sweep
  was found at `bd3dd7ea`. Whether work items are purged in production is UNKNOWN.
- mctl-api seals snapshots with prefix `cs_` (`internal/workitems/snapshots.go:36`), while DevLoop
  `.status.yaml` records `cs-<hex>`. Whether these are one concept needs an owner answer.
- The latest released Apache Jena / Fuseki 2 version, and any official image digest for it, were not
  determined in this run (see design pins). S2 must select and pin them.
- Effective production env values and live Argo health for mctl-api were not observable.
