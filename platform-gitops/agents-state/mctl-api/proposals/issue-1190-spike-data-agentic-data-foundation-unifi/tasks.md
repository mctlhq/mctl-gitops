# Tasks: issue-1190-spike-data-agentic-data-foundation-unifi

This proposal's implementer grant, if the owner approves it, covers **Slice S0 only**. S0 is one
documentation-only PR in mctl-api, confined to `docs/research/agentic-data-foundation/`. Tasks for
S1 to S6 are listed so they can be reviewed. Each of those slices needs its own proposal and owner
approval before any work starts.

Every test listed below is PLANNED and every result is UNMEASURED. Revision R4 carries forward the
R2 fixes from PR mctlhq/mctl-gitops#3063 and adds the R4 corrections. None of these have passed
independent review.


**R4.1 amendment (drafted by ChatGPT, owner GO_AMEND_R4.1).** Base R4 3f336aa73559008c6d420ef54ed93078750bf234; R3 normative text restored from f87e69b0d5bc61e1ade2309c66990ab7efe21548. Prior versions are provenance, not normative dependencies. Carried to main on 2026-12-10 by owner decision, together with fixes for the six P3 findings from the review of mctl-gitops#3128. Only the three proposal digest documents change; .status.yaml remains the historical R4 investigator record, not the provenance or approval of R4.1, and the proposal stays `proposed`. Landing this text is not a grant: no new grant or formal receipt exists for it. S0 documentation only; S1+ separately approved; no production data/runtime, external model calls or paid experiments; all tests PLANNED and results UNMEASURED; graph and semantic DEFER.

## S0: decision package (this proposal)

- [ ] 1. Write `inventory.md`.
  - Use the R4 pins: mctl-api `bd3dd7ea`, gitops `6598e6ac`, mctl-agents `cbecc067`, mctl-telegram
    `f0293c0b`, mctl-docs `c63588bf`, .github `a35d84ea`.
  - Re-pin these upstreams at S0 start, with license and lockfile status: auto-ontology `e9d9797d`,
    auto-ontology-eval `7eba11ea`, ossie-converters `f216d38a` (`nvidia/uv.lock`), graphiti
    `343a7bb1`, oxigraph `437cbb39` (release `v0.5.13`), jena `0258ea9a` (tag `jena-5.6.0` at
    `213d0a2c`). Record the latest Fuseki 2 release and all image digests as UNKNOWN unless observed.
  - Give every row a SHA-pinned file:line link and exactly one label.
  - Re-check the importers of mctl-agents `orchestrator/context_snapshot.py` at the pin. Do not rely
    on its line-20 comment.
  - Re-read the auto-ontology `docs/architecture.md` and `docs/mcp.md` at the new pin.
  - Label every R2/R3 observation and the R3 snapshot `cs-6ef7470082b4a8c4` HISTORICAL. Record the
    R4 `snapshot_id` from this proposal's `.status.yaml`.
  - DoD: no row lacks a label or pin; no manifest value is VERIFIED_DEPLOYMENT; no R2/R3 value is
    presented as current; upstream claims are labelled PROPOSED.
- [ ] 2. Write `owners-duplicates.md`.
  - Owners: .github#342, #339 and #309; mctl-telegram#1488 and #1325; mctl-docs#237; mctl-agents#989,
    #1127, #986 and #905.
  - Duplicates: `cs_` vs `cs-`; the Python vs Go ContextSnapshot; `surface_identity_links` vs
    `external_identities`; the two success-rate grains; the Auto Ontology OAuth server vs ZITADEL.
  - DoD: each item has one owner, and #1190 owns only the vocabulary, trace contract, benchmark and
    decisions.
- [ ] 3. Write `vocabulary.md`. Depends on 1.
  - Cover the keyed namespace (`assertion_key`, `assertion_id`, conflicts, targeted tombstones).
  - Cover the separate unkeyed observation namespace (`obs_id`, AMBIGUOUS_LINEAGE, no inferred
    correction, deleted on forget).
  - Cover the metric-definition record and the DevLoop edges.
  - DoD: every field maps to an existing column or is marked NEW (logical); no rule keys on
    `(source_ref, predicate)`; `obs_id` is never used as a fence.
- [ ] 4. Write `threat-model.md`. Include the complete threats and controls in design section 10, including:
  - GUC/role escalation;
  - aggregate hints;
  - shared upstream ingestion and embeddings, and spoofed headers;
  - fence linkability and key deletion;
  - unverified physical erasure;
  - DNS rebinding and alternate IP forms;
  - inherited model keys;
  - fixture drift.

  Depends on 3. DoD: every control references a test id below.
- [ ] 5. Write `fixture-spec.md` and `queries.md`.
  - Use Q1-Q11 (including Q10a-c) and RDF-01..RDF-04, renamed from R3's E1-E4, with every
    cross-reference updated.
  - Include the applicability matrix (APPLICABLE / NOT_APPLICABLE with a reason) and a separate
    CAPABILITY_GAP table.
  - Add `fixture.lock.template` and `versions.lock.template`. The latter has fields for commit,
    license, lockfile path and hash, release version and image digest per candidate, including Apache
    Jena/Fuseki, all left empty.
  - DoD: no "E1-E4" string refers to RDF tests; candidate A on Q4-Q7 is NOT_APPLICABLE with a reason;
    every issue acceptance item maps to a query.
- [ ] 5a. Write `metric-fixture-spec.md` and `metric-fixture.lock.template`.
  - Tables are shaped like `model_usage_records` (no tenant column), `work_items`, agent runs,
    lifecycle ownership and deployment records.
  - Include the unattributed cases: empty, orphan, mismatched tenant, cross-tenant join.
  - Include definition sets v1 and v2.
  - Write M1-M12 with exact answers or exact abstentions. M1 full-ledger tenant answer uniformly UNKNOWN independent of global rows; scoped attributed-only metric separate. Paired fixtures/adaptive windows must yield no foreign hint.
  - Document E0-as-is behaviour (`stats.go:870`, `2119`, `812-820`, `990-995`, `1194`) and the
    three E0c corrections.
  - The lock template lists generator version, seed, sizes, per-table row counts and sha256s, the
    whole-fixture sha256, the ground-truth sha256, definition hashes, units, grain, windows and the
    PostgreSQL image digest, all empty.
  - DoD: M2, M3 and M4 encode the E0 divergences; no production schema dump, DSN or query history.
- [ ] 5b. Write `ossie-mapping.md`: field-by-field mapping of the metric-definition record to Ossie
  YAML (lossless, lossy, unsupported) and the untrusted-import rules.
  - DoD: every definition field has a status; unknown fields are UNKNOWN, not assumed lossless.
- [ ] 5c. Write `model-roles.md`: the four roles against upstream defaults, Nebius and Cloudflare AI
  Gateway (endpoint, API shape, model, dimension, price source, fallback).
  - DoD: every cell is either sourced to a pinned document or UNKNOWN; the file states that no
    model was called and that a stubbed pipeline is not a model-quality benchmark.
  - State the stub key format `mctlstub_<run_id>_<role>_<128-bit random>` and the rule that a run
    accepts only the exact set it minted and rejects every inherited key. The keys themselves exist
    only at run time (S1, S5, S6), so S0 lists none. No model-quality claim.
- [ ] 6. Write `harness-spec.md`. It must specify:
  - resolved-address equality as the primary control (resolve once, literal-IP dial,
    `inet_server_addr()` check, no redirects, canonical IP parser that rejects alternate forms), with
    the denylist as defense in depth;
  - env refusal, exact current-run minted key set only, no inherited stub keys; reject remote/shared Docker daemon vars; dedicated local Linux Unix socket;
  - the sentinel, the internal network, limits and owned-only cleanup;
  - the SQL boundary: per-tenant login roles (NOINHERIT, no membership, NOBYPASSRLS, owning nothing);
    FORCE RLS constant per-role policies keyed on session_user/current_user; explicit admin policy; owner-materialized verified attribution; invoker views with exact safe base SELECT grants and denied raw sources; no role-map/GUC/SECURITY DEFINER fallback; the catalog proof extending
    `internal/glovo/control/prove.go` `proveRole`; harness-owned `BEGIN READ ONLY`, client deadline
    and cancel, and fetch cap; the allowlisted template surface; the defense-in-depth parser denylist.

  DoD: every check names its refusal test (H1-H14).
- [ ] 6a. Write `deletion-spec.md`.
  - Separate LOGICAL_DELETION from PHYSICAL_ERADICATION.
  - Give per-backend reclamation steps (PostgreSQL VACUUM FULL, CHECKPOINT and WAL switch; TDB2
    compaction and old generations; RocksDB compaction, or UNKNOWN; pgvector, caches, backups) and
    the bounded sentinel byte scan, with its scope and limits. A compressed or encrypted medium
    yields UNKNOWN.
  - Specify the source-level `replay_floor` fence, the keyed-fence threat model, and the fail-closed
    fallback on key deletion, fence expiry or a missing monotonic position.
  - Require authority-first forget, suspend all replay/rebuild including above-floor republish and immutable history until verified sanitized source/epoch; test correlation, restart and expiry; subject-to-observation index deletion.
  - Include the residue inventory template: "subject-derived = 0" vs "retained source-level fence".
  - DoD: no step targets a non-fixture database; no path claims physical deletion from zero visible
    rows.
- [ ] 7. Write `benchmark-plan.md`: metrics list (graph and M-series), cold and warm method, at least
  30 repeats after 5 warmups, peak cgroup memory (`memory.peak`, not RSS) and `cpu.stat`, RSS only
  if measured separately with its aggregation, pinned offline tokenizer labelled "estimate",
  human-timed review minutes, hardware record, bootstrap CIs, sweep 10^2 to 10^6 queries per day,
  and empty results matrices (graph and semantic) with every cell UNMEASURED.
  - DoD: the plan contains no numeric result.
  - Split shared-applicable results and gaps; report logical/physical deletion separately; unsupported Linux/cgroup/IP conditions UNKNOWN.
- [ ] 8. Write `adr-candidate.md` (status Proposed). Depends on 4-7. It contains:
  - the hard gates on applicable queries;
  - physical eradication as reported, never inferred as PASS;
  - the graph rule;
  - owner-required use cases; REUSE only with full required coverage; E0c three fixes only; evaluate E1/E2 or DEFER for required missing capability, adoption only with measured gates and budgets;
  - the R4 kill criteria;
  - recommendations: graph DEFER, semantic DEFER.

  DoD: no relative multipliers; no circular rule.
- [ ] 9. Write `traceability.md`. Map R4-P2-01..07 and R4-P3-01..05, plus every retained R2 and R3
  item (including Q10a-c/N8), to requirement, design section, task, negative test and expected
  evidence, each marked PLANNED/UNMEASURED. Depends on 1-8. DoD: no empty cell.
- [ ] 10. Write `README.md`.
  - Give the slice plan with scope, exit criteria, cost and "separate approval required".
  - Give the review procedure: full-document Claude and Agy technical reviews against the exact R4.1
    revision and digest; no reuse of the R3/R4 verdict; no formal independent PASS without a
    version-bound receipt from an enrolled reviewer and a satisfied Review Gate; no merge or
    implementer while the gate is missing (mctl-agents#986, #905).
  - DoD: no S0 task creates compiled or executed code.

## S1 (separate approval): harness guard, fixture, A and B
- [ ] 11. Build `internal/research/agenticdata/guard` (build tag `research`), implementing the
  task-6 checks with a recording dialer and resolver. DoD: H1-H10, H13 and H14 pass.
- [ ] 12. Build the fixture generator (seeded, JCS via `internal/jcs`, `secretscan` gate) with SQL,
  N-Quads and Graphiti exports, including keyed and unkeyed sources and per-subject sentinels.
  DoD: two runs produce an identical `fixture.lock`.
- [ ] 13. Implement candidate A. Depends on 11 and 12. DoD: the applicable queries run;
  NOT_APPLICABLE cells are recorded with reasons.
- [ ] 14. Implement candidate B: keyed revisions, the unkeyed `obs`, `replay_floor` and fail-closed
  replay, recursive CTE with `CYCLE`, and the PostgreSQL physical-deletion probe. Depends on 11
  and 12. DoD: Q1-Q11 (incl. Q10a-c) pass; N4a, N4b (labelled), N8 and N20 run.

## S2 (separate approval): RDF candidates
- [ ] 15. Implement Fuseki 2 / TDB2 with the version and image digest pinned. DoD: the applicable Q
  set and RDF-01..04 run; the TDB2 compaction probe is reported; or BLOCKED.
- [ ] 16. Implement Oxigraph with the external OWL and SHACL layer charged to it. DoD: as 15, with
  the RocksDB physical probe reported or UNKNOWN.

## S3 (separate approval): Graphiti
- [ ] 17. Produce the semantics comparison and pre-extracted replay. DoD: PARTIAL_COVERAGE or
  BLOCKED, with the reason.

## S4 (separate approval): graph results
- [ ] 18. Fill the shared-applicable matrix and the gaps table, compute the confidence intervals and
  the sweep, and apply the graph rule. DoD: one outcome; every cell is MEASURED, UNKNOWN, BLOCKED or
  NOT_APPLICABLE.

## S5 (separate approval): semantic E0-as-is, E0c, E1, E2
- [ ] 19a. Generate the metric fixture, then regenerate and verify `metric-fixture.lock` before
  measuring. DoD: N21 passes; any drift aborts.
- [ ] 19b. Implement the SQL boundary (roles, FORCE RLS, invoker views, catalog proof, harness-owned
  transaction). Depends on 11. DoD: H11, H12 and N15 pass, including the parser-bypassed cases.
- [ ] 19c. Implement E0-as-is, E0c and E1 on one ground truth. DoD: applicable M1-M11 give exact answers or exact abstentions; N/A cells have reasons and capability gaps; N12 and N13 pass where applicable; full-ledger tenant abstention is uniform, scoped metric separately labelled, and admin-only unattributed cases tested.
- [ ] 20. Implement E2: the Ossie round-trip with the pinned converter, and stubbed catalog steps.
  DoD: N14 and N18 pass; output is labelled "stubbed, not a model-quality benchmark".
- [ ] 21. Implement the upstream isolation checks: per-tenant instances, the proxy that strips
  headers, egress deny, and the harness stub keys. DoD: N16, N17, N19 and H13 pass, or the result is
  SINGLE_TENANT_SYNTHETIC_ONLY or BLOCKED, with reproduction commands.

## S6 (separate approval): semantic results
- [ ] 22. Fill the semantic matrix (the shared applicable subset plus the gaps) and apply the
  semantic rule and kill criteria. E3 runs only as a further, separately approved, segregated pilot.
  DoD: one outcome.

## Tests

S0 review checks:
- [ ] T1. Every inventory row has a pin and a label; no manifest-only value is VERIFIED_DEPLOYMENT;
  every upstream entry, including Jena, has a commit, a license and a lockfile status or UNKNOWN.
- [ ] T2. The traceability matrix has no empty cell, and every threat control references a test id.
- [ ] T3. The S0 diff touches only `docs/research/**`; `go build ./cmd/api` and the `server_test.go`
  tool count are unchanged.
- [ ] T4. No numeric benchmark, SLO, token saving or model-quality value appears in S0.
- [ ] T5. The applicability matrix has a value in every cell; no NOT_APPLICABLE cell is counted in a
  gate or a PASS; the gaps table is separate.
- [ ] T6. A grep shows no RDF test called E1-E4; every R2/R3 snapshot or observation reference is
  marked HISTORICAL.

Harness refusal tests. The recording dialer and resolver assert zero dials or zero writes.
- [ ] H1. A DSN host of `shared-pg-rw.platform-db.svc` is refused before resolve and dial.
- [ ] H2. A remote address, a `*.cluster.local` host or a cluster service IP is refused. A name
  resolving to an address other than the labelled container's is refused.
- [ ] H3. `KUBECONFIG`, `VAULT_TOKEN`, `AUDIT_DB_URL` or `WORK_ITEMS_DB_URL` in the env causes the
  start to be refused.
- [ ] H4. The CI `TEST_DATABASE_URL` is refused (wrong database name, no sentinel).
- [ ] H5, H6, H7. A missing sentinel, a wrong nonce or a mismatched `system_identifier` is refused
  before the first write.
- [ ] H8. Cleanup of an unlabelled or foreign resource is refused.
- [ ] H9. A runaway recursive query is killed by the client deadline and cancel; the SPARQL timeout
  fires.
- [ ] H10. `go test ./...` without the `research` tag runs no harness code.
- [ ] H11. Run as a tenant role with the parser bypassed: `INSERT`, `UPDATE`, DDL, `COPY`,
  `pg_read_file`, `dblink`, `lo_import`, `pg_sleep`, `set_config`, `SELECT ... FOR UPDATE`,
  `SELECT nextval`, `pg_advisory_lock`, a data-modifying CTE, a multi-statement string, a
  non-allowlisted view, security-definer function and raw/nonallowlisted source access. Each fails; direct enumerated safe relation columns may return only own verified rows under RLS. Verify admin-only positive and tenant-negative paths and policy/grant mutations.
- [ ] H12. `SET ROLE` to another tenant, `SET SESSION AUTHORIZATION`, setting any custom GUC, and a
  tenant literal in the SQL text each fail or return zero foreign rows. The catalog proof refuses to
  start when a reader has BYPASSRLS, a membership, owns a table, or a view lacks security_invoker, a policy is not role-constant, a raw grant exists, or the admin exception is reachable by a tenant.
- [ ] H13. A real-looking `NVIDIA_API_KEY`, `DEFAULT_MODELS_API_KEY`, `OPENAI_API_KEY` or a role
  `*_API_KEY` outside exact current-run minted set (including stale/foreign prefix), DOCKER_HOST/CONTEXT/TLS/CERT_PATH causes refusal before inspect/dial. A stub endpoint rejects
  any key that is not the minted one.
- [ ] H14. Alternate IP forms (`2130706433`, `0177.0.0.1`, `0x7f000001`, `::ffff:127.0.0.1`,
  `127.000.000.001`), a DNS answer that changes between lookups (rebinding), and an HTTP 3xx redirect
  to another host are all refused.

Negative benchmark tests. Each must pass on every candidate where the query is applicable.
- [ ] N1. Cross-tenant traversal or entailment returns zero results (Q1, RDF-04).
- [ ] N2. Same-name or same-email decoys produce zero links; a reversal leaves grants unchanged (Q8).
- [ ] N3. Revocation is denied by the authority read even with a stale projection. An unreachable
  authority also denies (Q9).
- [ ] N4a. Logical deletion: zero residual rows, triples, inferred edges, index entries, embeddings,
  caches and subject-derived keys, `obs_id`s or digests (Q9, M10). Retained source-level fences are
  listed separately.
- [ ] N4b. Physical eradication: backend reclamation plus a bounded sentinel scan. The result is
  `PHYSICAL_SCAN_NO_SENTINEL` with its scope, `PHYSICAL_SENTINEL_FOUND`, or `PHYSICAL_UNKNOWN`; it is
  never a PASS from visible rows.
- [ ] N5. The public-docs query returns zero private nodes; an injected instruction comes back only as
  a literal (Q6).
- [ ] N6. The negative causal control does not appear (Q3).
- [ ] N7. Feedback cannot promote an inference or certify a definition.
- [ ] N8. Q10a-c: multi-subject and multi-valued facts are kept; a same-version conflict is
  explicit; a targeted retraction preserves siblings; shuffled or duplicate replay gives identical
  digests; tenant lookalikes do not collide; unkeyed sources stay AMBIGUOUS_LINEAGE. The ground truth
  is the same in A, B and RDF.
- [ ] N9. An invalid SHACL instance fails, a malformed shape errors, and an unsupported feature is
  reported as unsupported (RDF-02, RDF-03).
- [ ] N10. A missing review and a conflicting approval digest are marked (Q11).
- [ ] N11. An empty digest, a tag-only image, or a missing lockfile status in `versions.lock` stops
  the start.
- [ ] N12. Ambiguous or unanswerable questions (M3, M6, M9) produce zero confident answers.
- [ ] N13. A null cost stays null; unknown health is never ready; `stuck`, `dead` and
  `handoff-stalled` stay distinct; deprecated definitions are flagged. Checked for E0c and later
  variants. E0-as-is failures are recorded as baseline evidence.
- [ ] N14. An inferred join through a non-unique key is rejected; no inferred draft gets certified.
- [ ] N15. A tenant-A slice shows zero tenant-B data in rows, metadata, errors, logs, caches and
  embeddings. Orphan, empty, mismatched and cross-tenant usage rows yield no amount, count or share
  hint (M1, M10). Paired fixtures differing only in foreign/unattributed rows and adaptive windows must not alter tenant full-total response/status/reason, metadata/cache/logs or observable timing class; scoped attributed-only metric fixed label. Admin global positive and tenant negative.
- [ ] N16. A client-supplied `x-auto-ontology-user-id` is refused at the proxy. The backend,
  ingestion and MCP ports are unreachable from outside.
- [ ] N17. Model-endpoint or internet egress fails; stubs record every request; the payloads contain
  no secret or PII markers.
- [ ] N18. A malformed, oversized or expression-injecting Ossie import is refused; the round-trip
  loss matches the mapping.
- [ ] N19. Tenant A's `search_terms`, `get_term`, `check_answerable` and `ask_question` return no
  tenant-B terms, samples, metadata or embeddings. Direct backend or ingestion access and spoofed
  internal headers are denied. Otherwise the result is SINGLE_TENANT_SYNTHETIC_ONLY.
- [ ] N20. Replay fence checks:
  - low-entropy guessing finds no subject in any retained fence;
  - tenants A and B with the same subject id do not collide;
  - the fence survives a restart;
  - below-floor and above-floor re-emission after forget are rejected; immutable-history rebuild and absent authority proof denied; only reauthorized sanitized authoritative snapshot/new epoch can resume; small-source timing linkage and source safety state tested;
  - after fence expiry or key deletion the source fails closed;
  - stable slots distinguish concurrent sibling facts; framed unkeyed exact duplicates are idempotent and distinct facts stay distinct; boundary-collision test and subject/object index deletion;
  - there is no stale resurrection.
- [ ] N21. Changing one fixture byte, ground-truth value or definition hash causes the
  `metric-fixture.lock` verification to abort the S5 run.

- [ ] T7. Amendment preservation: enumerate full Q1-Q11/Q10a-c, M1-M12, RDF-01..04, Entity/Assertion/Metric/Event fields, threats/controls, kill criteria and measurement protocol, tasks 5b/5c/7, all previous R2/R3/R4 IDs. Verify every original clause retained or explicitly replaced with a stricter correction; no normative "as in R3", no widened S0. Record diff and limitations.
- [ ] T8. Recompute canonical proposal digest with content_digest_of (ordered raw bytes, absent marker); bind exact commit/digest in Claude/Agy technical review. .status.yaml is historical R4, not new execution evidence. No old grant or receipts count; only canonical supersession and fresh independent receipt authorize technical gate, then separate human decision.
## Rollback

S0 is documentation only, so rollback is reverting the PR. There is no runtime, schema, helm or env
change to undo.

For S1 to S6, the harness removes only containers, networks and volumes labelled
`mctl.research.run=<run_id>` with a matching sentinel. `docker ps -a --filter
label=mctl.research.run` confirms that nothing remains. Reverting the PR removes the build-tagged
code. No production state and no model spend are ever created, so no production rollback exists.
