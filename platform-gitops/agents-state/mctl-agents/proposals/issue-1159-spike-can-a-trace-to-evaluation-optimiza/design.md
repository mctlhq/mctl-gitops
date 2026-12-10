# Design: issue-1159-spike-can-a-trace-to-evaluation-optimiza

## Current state

Source pinned: mctl-agents `main` at `f7df0f8d89f0c0c7a0067ec8c6a7d4c0ce3261f2` (2026-12-06). The issue's
amendment pinned `f565f693cd6dd255566673cd4e72c0ac21ab2199`. Line ranges below were re-read at the newer
SHA. Labels: SHIPPED means read in source. PLANNED means only in an open issue. UNKNOWN means not observable
by this run.

### What an "optimizer loop" would need, and what exists

| Loop stage | Existing seam (SHIPPED unless noted) | Gap for this question |
|---|---|---|
| Recorded runs ("traces") | `orchestrator/tracing.py`, `tracing_sdk.py`, `docs/observability/execution-traces.md` (#195). The doc says: "Nothing is exported in production yet", and the Collector has no trace backend (mctl-gitops#1280). | Production traces cannot be read today. They are not a usable input for the first slice. |
| Recorded outcomes | mctl-gitops `platform-gitops/agents-state/<service>/proposals/<slug>/` triplets with `.status.yaml` (`status`, `execution.trace_id`, `context.snapshot_id`, `source.issue`). The gitops checkout has git history (HEAD `1f10bbf`). Status counts across all services: 542 merged, 307 accepted, 139 proposed, 59 rejected, 58 needs-triage, 3 implemented. There are 203 proposal dirs under `mctl-agents/`. | Usable input. It has terminal outcome labels, but no per-case reason code. Failure *reasons* must be read from git history, the issue thread or human-input, and some will be unknown. |
| Retrieval evaluation | `orchestrator/context_eval.py` (ADR 015, #266 closed): `evaluate()`, `EvalRecord`, `OutcomeLink`, `METRICS_CONTRACT_VERSION = "adr-015/1"`. Lines 1-40 explicitly exclude final model-output scoring (#60) and any authority. `orchestrator/run_context_eval.py` `replay()` replays one WorkItem. Fixtures: `tests/fixtures/context_eval/{baseline.json,cases}`. | Reuse for the *retrieval* side metric only. It does not score task outcome. The two must stay separate. |
| Output-quality judge | mctl-agents#60 (OPEN): LLM-as-judge rubric for proposal/PR drift. No runner in source. | PLANNED. The judge rubric and ownership belong to #60. This spike consumes a rubric and does not create a judge framework. |
| Eval results in traces | mctl-agents#871 (OPEN), `mctl.eval.result` span events. | PLANNED. Not needed for an offline report. |
| Bounded model-proposed candidates | `orchestrator/assurance_adaptive.py` (#697): `ProbeCandidate` (L223), `validate_candidate` (L425), `execute_adaptive` (L628). Candidates carry no authority fields and are rejected rather than trimmed. The module "is imported by nothing in `orchestrator/`". | Its *pattern* can be reused: validate a closed-shape candidate before running it, and stop adaptation on any refusal. Its *types* are probe-specific, so they are not reused directly. |
| Typed budget stops | `orchestrator/assurance_harness.py` L72-124: closed `FAILURE_*`/`STOP_*` vocabularies (`STOP_TOOL_CALLS_EXHAUSTED`, `STOP_WALL_CLOCK_EXHAUSTED`, `FAILURE_UNOBSERVED`, and others). | Reuse the vocabulary style for spike stop reasons, so that a budget stop is a typed result and not an exception. |
| Regression promotion | mctl-agents#700 (OPEN): manual promotion of confirmed assurance findings into deterministic tests. It forbids turning stochastic judgments into hard CI gates. | Adjacent. A confirmed instruction regression could later become a #700-style fixture. Out of scope here. |
| Agent-version evaluation gate | mctl-agents#310 (CLOSED). A grep of `orchestrator/`, `tools/`, `.github/workflows/` for evaluation-suite/PASS-REVIEW-BLOCK found no eval-suite runner. `tools/publish_agent_release.py` computes `prompt_hash` (L326). `tools/check_binding_hash.py` checks binding hashes. | Closed issue, but no evaluation suite was found in the audited scope. Record it as `MISSING_IN_AUDITED_SCOPE` with the search terms used, not as absent everywhere. |
| Mutable instruction surfaces | Investigator prompt: `orchestrator/run_issue_investigator.py` `_build_prompt` (L2148). Its source is captured as `prompt_template=inspect.getsource(_build_prompt)` (L2843). Manifest `agents/_manifests/issue-investigator/agent.yaml` names `inline: orchestrator/run_issue_investigator.py:_build_prompt`. Skills: `orchestrator/service_skills.py` (#305) reads `.mctl/skills/manifest.yaml` + `SKILL.md` at a pinned SHA. `RESERVED_AUTHORITY_KEYS` (L81) rejects authority keys. | These are the two candidate surfaces. A skill already has a type-level "instructions only" boundary. A prompt overlay needs an equivalent check written in the spike tool. |
| Instruction audit | mctl-agents#1128 (OPEN): classify instructions as redundant, domain, skill or enforced gate, and measure them with a before/after prompt fixture. | Overlap: both need a prompt before/after fixture. This spike defines the fixture protocol; #1128 should reuse it rather than invent a second one. Recorded as a follow-up. |
| Declarative recipes | mctl-agents#1068 (OPEN): versioned DevLoop recipes on Temporal. | No overlap in the first slice. The optimizer must not become a recipe or a second orchestration plane. |
| Cost data | `orchestrator/usage_ledger.py` (ADR 012) sends per-turn usage deltas to mctl-api `POST /api/v1/usage/records`. | Exists. It could not be read from this run (see below). |
| Independent review | `orchestrator/review_receipts.py`, ADR 025: outcomes `PASS`/`CHANGES_REQUESTED`/`NEEDS_HUMAN`/`UNOBSERVABLE`. "Nothing consumes the gate yet." Receipts live only in mctl-api Tier B. | Possible corpus failure signal. Readability is UNKNOWN. |
| Deterministic triplet checks | `run_issue_investigator._landed_triplet_defects` (L656), `TRIPLET` (L475), `orchestrator/sdd/validate.py`, `orchestrator/proposal_tasks.parse_task_items` (L115). | Reusable as Tier-1 deterministic scoring. |
| Spike conventions | `docs/spikes/918/{corpus.yaml,results.json,evidence}` + `tools/spike_918_finding_oracles.py` (offline, no network, deterministic replay) + `tests/test_spike_918_report.py`. `docs/spikes/1073-holdout/protocol.md` covers independent holdout, frozen before run, and separate NOT_RUN/readiness/authorization states. | This spike follows both patterns. |

### Parent coordination

The .github#424 section "Evaluation-driven Agent Optimization Loop" (2026-12-01) already defines the offline
advisory loop, the W0 overlap table, the recommendation tokens `REUSE_EXISTING_ONLY | BOUNDED_OPTIMIZER_SPIKE
| DEFER_INSUFFICIENT_EVIDENCE`, and the rule that a winning score is not an authorization. Its 2026-12-04
addendum says "Keep #1159 the bounded experiment owner". This design implements that plan and adds nothing
outside it. The sibling spike #1156 (meta-harness gap analysis, proposal `issue-1156-...`, status `proposed`)
covers harness architecture, not instruction optimization. There is no overlap beyond citing the same ADRs.

### Deployed state checked

- `mctl_get_usage_summary(group_by=agent, since=2026-11-01)` was refused with HTTP 403
  `agent_scope_denied` ("outside the investigate scope of this agent run"). Per-run investigator cost was
  **not observed**.
- `mctl_get_agent(issue-investigator)` was refused (outside investigate scope). Active registry version was
  **not observed**.
- `mctl_list_agent_executions(agent_name=issue-investigator)` was refused (outside investigate scope).
  Execution history was **not observed**.
- `$MCTL_GITOPS_ROOT/agent-platform/execution-profiles/issue-investigator-default/profile.yaml` shows
  `budgetUsd: 8.00`, `timeoutSeconds: 7200`, `network: approved-providers-only`, mutation scopes
  `proposal-directory-write`, `issue-comment`, and model via CWFT env `ISSUE_INVESTIGATOR_MODEL=claude-opus-5-5`
  (comment L51). The header comment still says "$3.00 budget". The inconsistency is recorded under Open
  questions.
- `$MCTL_GITOPS_ROOT/agent-platform/releases/shadow/issue-investigator.yaml` exists. A shadow environment is
  declared in gitops. Whether it is live was not observed.
- `$MCTL_GITOPS_ROOT/services/admins/` lists `mctl-agents-worker`, `mctl-agents-worker-exec`,
  `mctl-agents-worker-implement`. Their runtime was not inspected because it is not needed for an offline
  spike.
- `$MCTL_GITOPS_ROOT/agents-state/*/proposals/*/.status.yaml`: status counts above, counted from the checkout
  at gitops HEAD `1f10bbf`.
- GitHub (read via `gh issue view`): #1128 OPEN, #1068 OPEN, #700 OPEN, #60 OPEN, #871 OPEN, #310 CLOSED,
  #266 CLOSED, #1156 OPEN; .github#424 body read, including W6 and the optimizer-loop section.

## Proposed solution

### AMEND scope and evidence discipline

[Advisory review](https://github.com/mctlhq/mctl-agents/issues/1159#issuecomment-7531578713) supersedes the earlier experimental design where inconsistent. Retained Current state above is the Investigator's dated inventory, not a current deployment claim. Refresh pins, linked PRs and live evidence only through authorized reads; Phase 0 offline tooling does not call APIs. The reported no-trace-backend state is a dated observation; production traces are optional, not a Phase 0 dependency. Historical directory counts are inventory only. Admin ledger read since December 1 grouped by execution_id returned no matching issue-investigator records and null cost, so cost remains UNKNOWN; $3 catalog estimate and $8 profile cap are not observed costs.

### Phase 0 — offline feasibility only

Deliver docs/spikes/1159-optimizer-loop.md, docs/spikes/1159/{overlap.yaml,protocol.yaml,corpus.yaml,baseline_tier1.json}, a minimal offline adapter tool only if gaps warrant it, and synthetic tests. Phase 0 makes zero additional evaluator/model calls, not zero engineering/CI cost. No runtime replay wiring.

1. Provenance: consume a separately prepared read-only history manifest pinned to GitOps commits; no git subprocess inside miner. Manifest binds canonical issue/lineage, initial Investigator output commit/hash, amended revisions and final disposition/outcome separately, as-of issue/repo/context/prompt/model identifiers (UNKNOWN if unavailable), reason codes and evidence provenance. A HEAD directory is not a historical original. If no trustworthy offline export exists, report missing lineage and stop/defer rather than silently substitute final text. Permit inventory-only cohorts, separate eligible quality-evidence cohort; count exclusions, unknowns, label/reason/version coverage and denominators. Distinguish scope/priority/owner, quality defect, infra/review/implementation and unknown. Never derive quality solely from merge, rejection or needs-triage. No raw text, sensitive metadata/path, credentials or restricted excerpts in committed artifacts; allowlisted opaque IDs/hashes/counts/codes only. Keep restricted source manifest and case/oracle bytes under appropriate access; no export to provider.
2. Split: group related issue/reinvestigation lineage and near-duplicates by deterministic linkage/topic/template rules reviewed by an independent author before freezing; exact hash disjointness is necessary but insufficient. Prefer temporal separation where feasible, stratify groups, report exclusions and class balance. Freeze universe, input/oracle hashes, split and exposure record before generation. Holdout author follows docs/spikes/1073-holdout/protocol.md; reflector cannot access held-out bytes, labels or lookup paths through tools/checkout. Missing exposure proof is UNKNOWN/EXPOSED; no independent claim, no candidate selection on holdout, fresh holdout for changes. No need to fabricate or disclose holdout content in Phase 0.
3. Structural checks: inventory sdd/validate.py (spec/delta, not a generic triplet validator), proposal_tasks.parse_task_items, _landed_triplet_defects and TRIPLET, context_eval, existing assurance and spike fixture contracts. Prefer compatible pure adapters; otherwise a narrow parity-tested check, not a second evaluator/runner. Avoid heavy Investigator imports and transitive subprocess/SDK execution; service_skills imports subprocess, so use pure constant/parity test without importing Git-backed resolution into offline tooling. Verify #310 linked evidence; #60 owns semantic rubric and #1128 shares fixture protocol; #700 owns deterministic regression promotion. Record checks as structural pass/fail/unobserved, with per-check denominator and missing coverage. No heading/EARS or merged-state score as semantic ground truth. Association by disposition is descriptive, not proof of causality; no significance or readiness claim from six cases. An independently justified quality oracle can support future evaluation even when structural scores do not distinguish workflow states.
4. Candidate guard: synthetic pure validation only. Bind exact base digest, canonical declared path and bounded editable block, parse unified patch and verify resulting bytes, reject multiple/ambiguous targets, traversal, symlinks, invalid headers/hunks, stale base, removal of protections, authority/model/budget/tool/approval changes and credential-shaped content. Test deletion, paraphrase and Unicode ambiguity; keyword screening is heuristic, not a security boundary. If semantic safety cannot be established, refuse/defer. Real replay requires separate externally enforced capabilities, isolation and review.
5. Protocol and report: freeze explicit version, eligibility, split, planned arm/trial rules, uncertainty and stop conditions; distinguish protocol drafted vs independently locked vs executed. Synthetic decision vectors only; never report an optimizer win. REUSE_EXISTING_ONLY, BOUNDED_OPTIMIZER_SPIKE and DEFER_INSUFFICIENT_EVIDENCE are all valid; derive recommendation from actual overlap/coverage/oracle readiness, not mere merged/non-merged discrimination. Missing semantic oracle, eligible independent data or budget evidence blocks confirmatory execution. Phase 1 NOT_RUN; authorization none.

### Phase 1a — reference only, NOT AUTHORIZED

Small feasibility screen, not equivalent to confirmatory evaluation: 3 disjoint dev cases, one fixed candidate and paired B/C1 (max 6 bounded calls). Proposed hard total $15, conditional on effective pricing/quota and feasibility preflight: 6 x <=$1.50 + <=$3 total diagnosis/generation/judge + $3 reserve. If full Investigator does not fit, propose a frozen narrow replay task explicitly labeled as such or stop; no hidden model/provider fallback. Zero incremental paid calls only if permitted quota/policy and quota use are observed and accounted. No IMPROVED verdict, no holdout access, no candidate promotion. Separate owner GO after Phase 0 review.

### Phase 1b — reference only, NOT AUTHORIZED

Only if Phase 1a feasibility and independent holdout/oracle gates pass, propose a new measured all-in budget and a separate GO. Baseline B, no-change B0 and one preselected C1, identical pinned inputs, at least six eligible held-out cases (at least two non-merged where meaningful), two trials, blind #60-approved independent judge or pre-registered independent human rubric. Negative unsafe candidate must be rejected before replay; irrelevant/no-change control planned separately and fully budgeted. Freeze thresholds before exposure: original confirmatory floor (4/6 gains above max per-case no-change noise and 0.5 rubric points; Tier-1 not worse; median cost <= baseline +25%; no regressions) is not relaxed to fit money; if evidence is incomplete, stop/INSUFFICIENT_EVIDENCE. Repeat judge sample and agreement bound (1 rubric point); explicit uncertainty and denominators; missing >1/3 or missing required safety/cost evidence blocks IMPROVED. Any new policy violation, out-of-scope write, status write or new denied attempt is REGRESSION, as are pre-registered quality regressions. Independent reviewer confirms; no promotion without separate proposal/PR/review.

Original 36 x $3 + $10 + ~$20 = ~$138 exceeds $120 soft stop at 80% of $150; $150 ceiling is withdrawn, not authorization. Before either paid stage verify measured all-in costs, model/provider, quota policy, isolated credentials/resources and egress, local usage semantics and full completion probability; account for attempts/retries/reflector/judge/repeats, distinguish estimate/provider/invoice cost. Reserve worst-case in-flight costs atomically before dispatch; 80% soft stop prevents new work unless pre-reserved completion within cap is proven, hard cap never exceeded; stop on unknown admission cost or accounting failure. Define time/concurrency limits with the future GO. No real credentials/private data or live replay in Phase 0. Future replay: local read-only frozen fixture, tmpfs output, no GitHub/MCTL/GitOps tokens or MCP side effects, provider-only approved egress, externally enforced policy and evidence of isolation. Candidate diff advisory only; no auto-adoption.

## Alternatives

Reuse existing evaluators and fixtures only if sufficient; bounded offline adapter if a proven gap; defer if corpus/oracle/cost or safety unavailable. Wait for traces only if needed; do not create trace store or semantic judge here. Do not extend adversarial probe types into a new optimization runtime.

## Platform impact

Additive offline artifacts only; no deployed configuration, runtime imports, prompt/skill/policy changes or new service. Phase 0 resource usage is ordinary engineering/CI; future budgets require separate authorization. Restricted data remains restricted. Structural checks, guards and synthetic decisions cannot establish operational safety or optimizer efficacy. Existing governance, review, approval and release gates retained.
