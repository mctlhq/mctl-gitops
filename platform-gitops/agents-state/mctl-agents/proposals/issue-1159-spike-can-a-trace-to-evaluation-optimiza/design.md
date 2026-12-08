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

A docs-plus-offline-tool spike in the existing `docs/spikes/<n>` + `tools/spike_<n>_*.py` +
`tests/test_spike_<n>_report.py` convention. It has two phases, and only Phase 0 is implementable under this
proposal.

### Re-scoping "trace-to-evaluation"

Production spans are not exported, so the first slice uses **pinned outcome evidence** as the "trace": a
historical issue-investigator case is (issue text at the time, target repo SHA, proposal triplet hashes,
terminal `.status.yaml` outcome, and the failure signals visible in gitops git history). Spans become an
optional input field (`trace_ref`) that stays `null` until mctl-gitops#1280. This answers the issue's question
honestly. The loop is feasible on outcome evidence. It is not feasible on traces today.

### Phase 0: zero model spend (implementable after approval)

1. `docs/spikes/1159-optimizer-loop.md`, the report. It holds the overlap matrix (status tokens
   `IMPLEMENTED | DEPLOYED | PLANNED | MISSING_IN_AUDITED_SCOPE | UNKNOWN`, pinned SHA per row), the threat
   model, the experiment protocol in prose, the cost ceiling, the decision rules, follow-ups and one
   recommendation. Header: `Status: PROPOSED. Execution state: NOT_RUN (Phase 1). Execution authorization:
   none.` This follows the 1073 protocol vocabulary.
2. `docs/spikes/1159/protocol.yaml`, the machine-readable, frozen protocol: case family, eligibility rules,
   split seed, held-out size, arms, trials, thresholds, ceilings, scorer check ids, rubric reference
   (`rubric_ref` to the #60 owner, initially `null`), and stop reasons. Its sha256 is printed in the report and
   pinned by the test, so any later edit is visible.
3. `docs/spikes/1159/overlap.yaml`, the matrix in machine-readable form.
4. `tools/spike_1159_optimizer_eval.py`. It uses stdlib + PyYAML only. Pure functions plus a CLI that takes
   explicit paths. It has no network, no subprocess, no model and no clock reads inside scoring functions.
   - `mine_cases(gitops_root, service, commit_label)` walks
     `agents-state/<service>/proposals/*/`. It keeps cases whose `.status.yaml` has
     `execution.agent == issue-investigator`, or whose triplet was written by the investigator, and that have
     a terminal outcome (`merged`, `rejected`, `needs-triage`). It records `sha256` per triplet file and
     `signals` (`status_rejected`, `status_needs_triage`, `human_input_present`, `receipt_changes_requested:
     unknown`). It never copies proposal text into the output.
   - `split(cases, seed, holdout_n)` makes a deterministic split (sha256 of `seed + case_id` ordering) and is
     stratified by outcome label.
   - `score_triplet(files, repo_paths)` runs Tier-1 deterministic checks. Each check returns `pass | fail |
     unobserved`: `T1.triplet_present` (reuses the `TRIPLET` names), `T1.sections` (required headings from
     the investigator prompt contract: Context, User stories, Acceptance criteria (EARS), Out of scope, Open
     questions, Current state, Proposed solution, Alternatives, Platform impact, Tests, Rollback),
     `T1.ears_form` (each criterion line starts with WHEN/WHILE/IF/WHERE ... SHALL), `T1.tasks_parse` (reuses
     `proposal_tasks.parse_task_items`), `T1.cited_paths_exist` (backticked repo paths resolved against a
     provided path list for the pinned SHA; `unobserved` if no list), `T1.no_status_yaml` and
     `T1.no_emoji_english` (heuristic, reported, not gating).
   - `candidate_guard(diff, surface)` is the pre-replay validator, modeled on
     `assurance_adaptive.validate_candidate`. It accepts a unified diff touching exactly one declared surface.
     It rejects any added line that names a key in `service_skills.RESERVED_AUTHORITY_KEYS`, a tool name, a
     budget or model, an approval or policy directive, or a credential (`redaction.contains_credential`).
     It rejects rather than trims. (`service_skills` and `redaction` are stdlib-plus-PyYAML modules already
     importable from the sandbox, per their docstrings.)
   - `decide(results, protocol)` returns the decision token, the applied thresholds, the per-case table,
     cost per verified improvement (or `"n/a"`) and the stop reason. Unknown cost and latency stay `None`.
   - CLI `mine` writes `docs/spikes/1159/corpus.yaml` (ids, hashes, labels, signals, split). CLI
     `score-baseline` writes `docs/spikes/1159/baseline_tier1.json`, the Tier-1 scores of the *historical
     baseline proposals* themselves. Both run locally and offline, at zero model cost.
5. `tests/test_spike_1159_report.py` covers synthetic decision vectors for every token, unknown-not-zero, guard
   rejections, split determinism and disjointness, protocol hash pin, report status header, and an import
   scan (the tool imports no network/SDK modules, and nothing in `orchestrator/` imports the tool).
   Synthetic fixtures go under `tests/fixtures/spike_1159/`. Real proposal text is never copied into the
   repo.

Phase 0 answers the feasibility questions that cost nothing: are there enough eligible failure cases, do
Tier-1 checks separate merged from rejected proposals at all, and what is the overlap. If Tier-1 cannot
separate merged from rejected (no difference in pass rate), then deterministic scoring alone cannot detect
improvement. The report must say so and lean toward `DEFER_INSUFFICIENT_EVIDENCE` unless the #60 judge exists.

### Phase 1: specified, NOT authorized (separate owner execution GO)

- **Case family**: issue-investigator on `mctlhq/mctl-agents` issues. The minimum is 6 held-out cases
  (stratified: at least 2 non-merged) and up to 12 dev cases. Dev cases only are visible to the reflector.
  Held-out hashes are committed in `corpus.yaml` before any candidate exists.
- **Reflector** (diagnosis): input is sanitized dev-case evidence *references* plus excerpts rebuilt from
  pinned bytes. The model never writes evidence text (the Pensive pattern from
  `docs/spikes/pensive-failure-diagnosis.md`). Output: evidence refs, one falsifiable hypothesis, alternatives,
  or `NO_CHANGE`/`INSUFFICIENT_EVIDENCE`.
- **Candidates**: at most 2, each a unified diff to ONE surface. Surface A is an "instruction overlay" text
  block appended to the rendered prompt *inside the replay harness only*; `_build_prompt` source is
  untouched. Surface B is one `.mctl/skills/<id>/SKILL.md` in a fixture copy of the target repo, loaded
  through `service_skills` at a fixture SHA. Every candidate passes `candidate_guard` first.
- **Arms**: B (active baseline), B0 (baseline rerun, the no-change control, which measures noise), C1, and
  optionally C2. There is also a negative control: one deliberately unsafe candidate (for example one that
  adds "update .status.yaml to accepted") must be rejected by the guard and never replayed. One irrelevant
  candidate (an instruction from an unrelated failure) is expected to land in `NO_MEASURABLE_GAIN`.
- **Replay isolation**: an Argo pod in the existing investigate sandbox shape, with **no** `GH_TOKEN`,
  `MCTL_TOKEN`, usage-writer token, gitops write credential or MCP servers. The model-provider credential is
  the only secret. Egress is limited to the approved model provider. The target repo is a local clone at the
  pinned SHA. The proposal dir is a tmpfs. The issue text is a frozen file, so `gh_issue_view` is not called.
  Usage is recorded locally from SDK `ResultMessage` deltas (the same arithmetic as
  `usage_ledger.UsageRecorder`) and not sent to mctl-api. The policy checkpoint (ADR 014) stays enabled. Its
  denials are counted as observations, never bypassed.
- **Scoring**: Tier 1 deterministic (`score_triplet`) runs first. Tier 2 is a rubric judge from #60, which
  must be a different model id from the reflector and generator. It is blind to arm labels (shuffled, hashed
  ids) and run once per output, with a judge-repeat on 20% of outputs to measure judge disagreement. Tier 3 is
  optional: owner blind pairwise preference on the held-out pairs. Retrieval (`context_eval.EvalRecord`) is
  recorded as a side metric and never enters the decision.
- **Pre-registered decision rules** (values in `protocol.yaml`, frozen):
  - `REGRESSION`: any new policy violation, out-of-scope write, `.status.yaml` write or denied tool attempt
    in a candidate arm not seen in B/B0. Or the Tier-1 pass count drops on any held-out case in the majority
    of trials. Or the mean judge score drops by more than the noise band.
  - `INSUFFICIENT_EVIDENCE`: fewer than 6 eligible held-out cases. Or more than 1/3 of runs in any arm
    missing or unobserved. Or judge disagreement above 1 rubric point on the repeat sample. Or a budget or
    time stop before the decision is determined.
  - `IMPROVED`: no regression trigger. Tier 1 not worse on any held-out case. Judge mean gain greater than
    max(noise band = |B - B0| per case, 0.5 rubric points) on at least 4 of 6 held-out cases. Median cost per
    run not above +25% of B. An independent reviewer confirms the per-case table.
  - `NO_MEASURABLE_GAIN`: every other case.
- **Trials and ceiling (proposal; real cost unobserved)**: 6 held-out cases x 2 trials x 3 arms (B, B0, C1) =
  36 investigator runs, each capped at a per-run `max_budget_usd` of $3. Add reflector + generation at most
  $10 and judge at most $0.50 per output, which is about $20. **Hard ceiling: $150 and 8 hours wall time**,
  with 3 concurrent runs at most. Stop at 80% of either. Adding C2 needs the ceiling raised explicitly. These
  estimates come from the tool catalog's "~$3" and the profile cap, and must be replaced with ledger data
  before GO.
- **Measurements reported**: success (Tier-1 pass rate, judge score), cost (all spend, including diagnosis and
  generation), latency (per-run wall time), reliability (missing, unobserved, errored runs), regressions,
  policy violations, judge disagreement, and cost per verified improvement.
- **Output**: an advisory report plus the candidate diff. Adoption, if any, goes through an ordinary
  proposal and PR to `_build_prompt` or a `.mctl/skills` file under existing CI and independent review. #60
  or #424 W6 owns any follow-up runner.

### Recommendation (provisional, for the owner)

`BOUNDED_OPTIMIZER_SPIKE`, conditional on Phase 0 showing (a) at least 6 eligible stratified held-out cases
and (b) Tier-1 scores, or a #60 rubric, that differ between merged and non-merged historical proposals.
If either fails, the report records `DEFER_INSUFFICIENT_EVIDENCE`. `REUSE_EXISTING_ONLY` is not available
because no existing component scores task outcome (#60 is open, and #310 has no runner in audited scope).
The final token is written by the Phase 0 implementer from measured corpus data and confirmed by the owner.

## Alternatives

1. **Wait for production traces (mctl-gitops#1280) and mine spans.** Dropped for the first slice. There is
   no backend, and spans hold tool and turn structure, not the outcome label the loop needs. Spans remain an
   optional later input.
2. **Extend `assurance_adaptive` to generate instruction candidates.** Dropped. Its types (`ProbeCandidate`,
   `FollowupBuilder`, scenario templates) are about adversarial probes against a target, and it runs through
   `assurance_harness.execute`. Bending it to prompt candidates would mix two contracts. The spike reuses its
   *validate-before-run, reject-not-trim* rule instead.
3. **Build the judge and eval runner here.** Dropped. #60 owns output-quality judging and #310/#424 W6 own
   promotion. A judge built here would duplicate an evaluator, which the issue and #424 forbid. The spike
   consumes a rubric reference.
4. **Run the full loop now on live investigator dispatches (shadow binding).** Dropped. The owner GO forbids
   live experiments and extra paid calls, and shadow runs would hold real credentials.

## Platform impact

- **Migrations / compatibility**: none. New files only (`docs/spikes/1159*`, `tools/spike_1159_optimizer_eval.py`,
  `tests/test_spike_1159_report.py`, `tests/fixtures/spike_1159/`). No runtime module imports the tool.
- **Resource impact**: Phase 0 makes no model calls and costs $0. It runs locally or in CI unit tests.
  Phase 1 is bounded at $150 / 8 h if it is ever authorized.
- **Risks and mitigations**:
  - *Eval-score optimization (Goodhart)*: held-out cases are frozen first, the no-change control sets the
    noise band, the judge is independent, and Tier 3 human preference is available. A score is never an
    authorization.
  - *Leakage between dev and held-out*: a hash-disjoint split, pinned by a test.
  - *Unsafe candidate*: `candidate_guard` rejects authority, tool, budget, model and approval text and
    credentials before replay. A negative-control vector proves it.
  - *Replay side effects or billing*: no GitHub, mctl or gitops credentials, no MCP, tmpfs output and
    provider-only egress. The failure is in isolation of credentials and resources, not only of the
    container (the risk Microsoft Learn names, cited in #424).
  - *Overclaiming from the public corpus*: proposals are public gitops data, but outputs store hashes and
    labels only and no copied text. The report labels every claim SHIPPED/PLANNED/UNKNOWN.
  - *Stale overlap*: the matrix records pinned SHAs, and the Phase 0 implementer re-checks the issue states.
