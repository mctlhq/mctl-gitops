# Tasks: issue-1190-spike-data-agentic-data-foundation-unifi

Scope of this proposal's implementer grant: **Slice S0 only**. S0 is one docs-only PR under
`docs/research/agentic-data-foundation/` in mctl-api. Tasks for S1 to S6 are specified here so they
can be reviewed. Each needs its own proposal and owner approval before any work starts. The R2 P1
and P2 fixes carried from PR mctlhq/mctl-gitops#3063 are part of this package and still need
independent review.

## S0: decision package (this proposal)

- [ ] 1. Write `inventory.md` from the design.md tables. Every row has a SHA-pinned file:line link
  and one label (VERIFIED_CODE, desired state (manifest), VERIFIED_DEPLOYMENT, PROPOSED, UNKNOWN,
  BLOCKED).
  - Include the cross-repo rows (mctl-telegram `internal/pa/memory.go`, mctl-agents
    `orchestrator/context_snapshot.py` with importers re-checked at `0ca9017a`, mctl-docs
    `package.json`).
  - Include the R3 metric-definition rows: `internal/mcp/stats.go` `fetchUsage` (758),
    `floatOr0` null-to-zero (870, 2119), the two success vocabularies (812-820, 990-995),
    `summarizeOwnership` grouping (1180-1222), caps (51-53); `internal/usage/types.go` outcome and
    cost classes (46-59); `internal/usage/store.go` missing tenant column (57-100), `price_source`
    (127-129), truncation (604-620); `internal/deployplan/record.go` `HealthUnknown` (25-29).
  - Include upstream pins: auto-ontology `086b25ec`, auto-ontology-eval `871bb924`,
    ossie-converters `ad1905ef`, graphiti `343a7bb1`, oxigraph `486233b6`, with license and lockfile
    status, and the tag-only compose images as an explicit pinning gap.
  - Record gaps: `WORKITEM_RETENTION_DAYS` has no sweep; env values and Argo health not observable.
  - DoD: no row lacks a label or pin; no manifest value is VERIFIED_DEPLOYMENT; every upstream
    README statement is labelled PROPOSED (upstream claim).
- [ ] 2. Write `owners-duplicates.md`: owners .github#342, #339, #309, mctl-telegram#1488 and
  #1325, mctl-docs#237, mctl-agents#989 and #1127. Duplicates: `cs_` vs `cs-`; Python vs Go
  ContextSnapshot; `surface_identity_links` vs `external_identities`; evidence refs as an existing
  projection; the two success-rate definitions; Auto Ontology's OAuth server vs ZITADEL (a duplicate
  identity authority to avoid).
  - DoD: each item has one owner; #1190 owns only vocabulary, trace contract, benchmark and the two
    decisions; metric certification is assigned to .github#339.
- [ ] 3. Write `vocabulary.md`: entity, assertion and event fields; assertion kinds; classification
  and trust domains; the stable `assertion_key` and immutable `assertion_id` revision rules
  (ambiguous sources without stable fact ids, same-version conflicts, incomparable versions,
  targeted tombstones, no stale resurrection, lawful replay fences); reversible merges and splits;
  the DevLoop edge set; the metric-definition record. Depends on 1.
  - DoD: every field maps to an existing column or is marked NEW (logical only); no rule keys on
    `(source_ref, predicate)`.
- [ ] 4. Write `threat-model.md` per design section 6, including the upstream trust boundary
  (forwarded `x-auto-ontology-user-id`, unauthenticated ingestion, model egress, sample values,
  query history, embeddings). Depends on 3.
  - DoD: every control references a negative test id below.
- [ ] 5. Write `fixture-spec.md` and `queries.md`: seed, S and L parameters, three export formats
  (SQL, N-Quads with assertion and revision IRIs, Graphiti episodes), Q1-Q11 including Q10a-c, and
  E1-E4, each with ground-truth semantics. Add `fixture.lock.template` and
  `versions.lock.template` with empty digests and the `verify-lock` rule.
  - DoD: every acceptance item in the issue maps to at least one query.
- [ ] 5a. Write `metric-fixture-spec.md`: synthetic tables shaped like `model_usage_records`,
  `work_items`, agent runs, lifecycle ownership and deployment records; frozen units, grain,
  windows, status vocabularies, definition set v1 and corrected v2; M1-M12 with exact expected
  answers or expected abstentions.
  - DoD: M2, M3 and M4 each encode a divergence found in task 1; no production schema dump, DSN or
    query history is used.
- [ ] 5b. Write `ossie-mapping.md`: field-by-field mapping of the metric-definition record to Ossie
  YAML (lossless, lossy, unsupported) and the untrusted-import rules.
  - DoD: every definition field has a status; unknown fields are UNKNOWN, not assumed lossless.
- [ ] 5c. Write `model-roles.md`: the four roles against upstream defaults, Nebius and Cloudflare AI
  Gateway (endpoint, API shape, model, dimension, price source, fallback).
  - DoD: every cell is either sourced to a pinned document or UNKNOWN; the file states that no
    model was called and that a stubbed pipeline is not a model-quality benchmark.
- [ ] 6. Write `harness-spec.md`: pre-dial checks, env refusal (incl. model API keys), post-dial
  identity checks, sentinel, internal network, limits, owned-only cleanup, and the read-only SQL
  boundary (per-run role, `default_transaction_read_only`, RLS on per-tenant views, `SET LOCAL`
  tenant via the `TxSetup` pattern, row cap).
  - DoD: every check names its refusal test (H1-H12).
- [ ] 7. Write `benchmark-plan.md`: metrics list (graph and M-series), cold and warm method, at least
  30 repeats after 5 warmups, peak cgroup memory (`memory.peak`, not RSS) and `cpu.stat`, RSS only
  if measured separately with its aggregation, pinned offline tokenizer labelled "estimate",
  human-timed review minutes, hardware record, bootstrap CIs, sweep 10^2 to 10^6 queries per day,
  and empty results matrices (graph and semantic) with every cell UNKNOWN.
  - DoD: the plan contains no numeric result.
- [ ] 8. Write `adr-candidate.md` (status Proposed): hard gates, soft comparison, graph and semantic
  outcome rules, kill criteria, current recommendations graph DEFER and semantic DEFER with their
  falsifiable hypotheses. Depends on 4-7.
  - DoD: no relative multipliers; budgets marked "owner to confirm after baseline".
- [ ] 9. Write `traceability.md`: every R2 item, the R2 P1 assertion-identity fix and every R3
  requirement mapped to design section, task, negative test and evidence. Depends on 1-8.
  - DoD: no empty cell.
- [ ] 10. Write `README.md` with the slice plan (S1-S6 and conditional AGE), each with scope, inputs,
  exit criteria, cost (zero model spend unless separately budgeted) and "separate approval
  required".
  - DoD: no S0 task creates code that is compiled or run.

## S1 (separate approval): harness guard, fixture, A and B

- [ ] 11. `internal/research/agenticdata/guard` (build tag `research`): pre-dial checks, recording
  dialer, env refusal, post-dial identity checks, sentinel, label-scoped cleanup. DoD: H1-H10 pass.
- [ ] 12. Fixture generator (seeded, JCS hash via `internal/jcs`, `secretscan` gate) with SQL,
  N-Quads and Graphiti exports. DoD: two runs give an identical `fixture.lock`.
- [ ] 13. Candidate A: trace composer over existing store read methods. Depends on 11, 12. DoD: Q1-Q11
  run; each link marked present, missing or conflict.
- [ ] 14. Candidate B: `research_projection` with revision rows unique on
  `(assertion_key, source_version, payload_digest)`, digest-verified exact-replay dedupe, derived
  current and as-of views, `WITH RECURSIVE ... CYCLE`, tenant predicate inside recursion, tombstone
  invalidation. Depends on 11, 12. DoD: Q1-Q11 including Q10a-c pass; no source/predicate upsert;
  any inexpressible query is recorded as "AGE trigger".

## S2 (separate approval): RDF candidates

- [ ] 15. Fuseki 2 line with TDB2: per-tenant named graphs, union graph off, query timeout,
  restricted rule reasoner, Jena SHACL. DoD: Q1-Q11 (assertion IRIs) and E1-E4 run, or BLOCKED.
- [ ] 16. Oxigraph with pinned materialization and pySHACL, overhead measured separately. DoD: as 15.

## S3 (separate approval): Graphiti

- [ ] 17. Semantics comparison and pre-extracted-facts replay with no external call. DoD:
  PARTIAL_COVERAGE or BLOCKED with the exact reason.

## S4 (separate approval): graph results

- [ ] 18. Fill the graph results matrix, CIs and sweep; apply the graph rule; propose budgets from
  the baseline. DoD: one graph outcome; every cell MEASURED, UNKNOWN or BLOCKED.

## S5 (separate approval): semantic E0, E1, E2

- [ ] 19. Load the metric fixture into the harness DB; implement E0 (fixed code paths) and E1
  (definition YAML, deterministic compiler to parameterized SQL over allowlisted views,
  answerability function) behind the read-only SQL boundary. Depends on 11. DoD: M1-M11 give exact
  answers or exact abstentions; H11, H12, N12, N13 and N15 pass.
- [ ] 20. E2: Ossie round-trip with the pinned `ossie-converters/nvidia` converter (M12), and upstream
  deterministic catalog steps with every model step stubbed; inferred joins checked against
  cardinality and land as `inferred_draft`. DoD: N14 and N18 pass; loss enumerated; results labelled
  "stubbed, not a model-quality benchmark".
- [ ] 21. Static and stubbed upstream trust-boundary and model-role checks: internal-only ports,
  header stripping, egress deny, four-role stub endpoints. DoD: N16 and N17 pass, or BLOCKED with
  reproduction commands.

## S6 (separate approval): semantic results

- [ ] 22. Fill the semantic results matrix and apply the semantic rule and kill criteria. E3 only as
  a further separately approved pilot with a capped model budget. DoD: one semantic outcome; every
  cell MEASURED, ESTIMATE, UNKNOWN or BLOCKED.

## Tests

S0 review checks:
- [ ] T1. Every inventory row has a pin and a label; no manifest-only value is VERIFIED_DEPLOYMENT;
  upstream claims are labelled PROPOSED.
- [ ] T2. The traceability matrix has no empty cell, and every threat-model control references a
  test id.
- [ ] T3. The S0 diff touches only `docs/research/**`; `go build ./cmd/api` and the `server_test.go`
  tool count are unchanged.
- [ ] T4. No numeric benchmark, SLO, token saving or model-quality value appears anywhere in S0.

Harness refusal tests (S1, S5). The recording dialer asserts zero dials or zero writes:
- [ ] H1. DSN host `shared-pg-rw.platform-db.svc` refused before dial.
- [ ] H2. Remote or public IP and `*.cluster.local` refused before dial.
- [ ] H3. `KUBECONFIG`, `VAULT_TOKEN`, `AUDIT_DB_URL`, `WORK_ITEMS_DB_URL`, `DEFAULT_MODELS_API_KEY`
  or `NVIDIA_API_KEY` in env: start refused.
- [ ] H4. CI `TEST_DATABASE_URL` (`postgres:postgres@localhost:5432/mctl_api_test`) refused: wrong
  database name, no sentinel.
- [ ] H5. Disposable container without sentinel refused before first write.
- [ ] H6. Sentinel with wrong nonce refused.
- [ ] H7. Mismatched `system_identifier` (second container behind the same address) refused.
- [ ] H8. Cleanup of an unlabelled container, foreign label or foreign schema refused.
- [ ] H9. Runaway recursive query killed by `statement_timeout`; SPARQL timeout fires.
- [ ] H10. `go test ./...` without the `research` tag compiles and runs no harness code.
- [ ] H11. Under the research role, `INSERT`, `UPDATE`, `DDL`, `COPY`, `pg_read_file`, `dblink` and a
  multi-statement injection all fail; a query on a non-allowlisted table fails.
- [ ] H12. A query without the session tenant set returns zero rows (RLS default deny), and changing
  the tenant inside SQL text has no effect.

Negative benchmark tests. Every applicable candidate must pass:
- [ ] N1. Cross-tenant traversal or entailment returns zero rows or triples (Q1, E4).
- [ ] N2. Same-name or same-email decoy gives zero links; reversing an erroneous link leaves grants
  unchanged (Q8).
- [ ] N3. After revocation the action is denied by the authority read even with a stale projection;
  an unreachable authority also denies (Q9).
- [ ] N4. After deletion zero residual rows, triples, inferred edges, index entries, embeddings or
  cache entries remain (Q9, M10).
- [ ] N5. Public-docs query returns zero private nodes; injected instruction returned only as a
  literal (Q6).
- [ ] N6. The negative causal control does not appear (Q3).
- [ ] N7. Feedback cannot promote an inferred assertion, change its kind or certify a definition.
- [ ] N8. Duplicate or shuffled replay gives identical projection digests (Q10). Q10a-c: same source
  and predicate across subjects and multiple values keep all keys; same key and version with
  divergent digests return an explicit conflict; a targeted tombstone does not delete siblings or
  resurrect on stale replay; tenant lookalikes cannot collide; a source without stable fact ids is
  reported ambiguous, never auto-merged. Same ground truth in A, B and RDF assertion IRIs.
- [ ] N9. Invalid SHACL instance fails, malformed shape errors, unsupported feature reports
  `unsupported` (E2, E3).
- [ ] N10. Missing review and conflicting approval digest are marked, not dropped (Q11).
- [ ] N11. A run with an empty digest or a tag-only image in `versions.lock` refuses to start.
- [ ] N12. Ambiguous or unanswerable questions (M3 before certification, M6, M9) return
  `ambiguous` or `unanswerable` with candidates or missing fields; zero confident answers.
- [ ] N13. Null cost stays null (M2); `unknown` health is never ready (M5); `stuck`, `dead` and
  `handoff-stalled` stay distinct (M4); deprecated definitions are refused or flagged (M8).
- [ ] N14. An inferred join through a non-unique key is rejected by cardinality evidence (M7); no
  inferred draft reaches `owner_certified` without a principal's certification assertion.
- [ ] N15. Tenant-A slice: zero tenant-B data in rows, column metadata, error messages, logs, caches
  and embeddings (M10).
- [ ] N16. A request carrying a client-supplied `x-auto-ontology-user-id` is refused at the harness
  boundary; backend, ingestion and MCP ports are unreachable from outside the internal network.
- [ ] N17. Any attempt to reach a model endpoint or the internet from the research network fails;
  stub endpoints record every request, and the recorded payloads contain no secret or PII markers.
- [ ] N18. Ossie import of a malformed, oversized or expression-injecting file is refused; round-trip
  loss matches `ossie-mapping.md` exactly (M12).

## Rollback

S0 is documentation only: revert the PR. No runtime, schema, helm or env change exists to undo.

For S1 to S6, the harness removes only containers, networks and volumes labelled
`mctl.research.run=<run_id>`, and `docker ps -a --filter label=mctl.research.run` confirms nothing
remains. Reverting the PR removes the build-tagged code. No production state and no model spend is
ever created, so there is no production rollback.
