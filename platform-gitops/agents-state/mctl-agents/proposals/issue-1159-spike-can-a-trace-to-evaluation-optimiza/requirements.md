# Spike #1159: Offline evaluation loop for ranked changes to DevLoop agent instructions and skills

## Context

Issue mctlhq/mctl-agents#1159 (scout-generated, lifecycle `proposed`) asks whether an evaluation loop
that starts from recorded runs ("trace-to-evaluation", the Microsoft Foundry optimizer pattern reported by
InfoQ on 2026-11-30) can propose ranked changes to DevLoop agent instructions and skills. The owner decision
of 2026-12-08 (GO_RESEARCH) authorizes one investigator-only run. That run must produce: a refreshed overlap
map against mctlhq/.github#424 W6, mctl-agents#60, #700, #1128 and #1068; one minimal offline optimizer slice;
a fixture and held-out evaluation protocol; independent scoring; baseline, candidate and no-change controls; a
cost and time ceiling; an isolation and rollback plan; and measurable decision criteria. It stops at
`proposed`. No live experiments, no extra paid benchmark calls, no implementer dispatch, no automatic
skill or prompt promotion, no policy change, no production access.

This matters because .github#424 ("Evaluation-driven Agent Optimization Loop", 2026-12-01) already names this
issue as the owner of the bounded experiment. It lists the reuse boundary: no new agent runtime, evaluator
store or approval authority. The code read for this proposal shows the seams that exist and the ones that do
not. `orchestrator/context_eval.py` scores retrieval only and excludes output scoring. `orchestrator/
assurance_adaptive.py` bounds model-proposed probe candidates but is imported by nothing. `orchestrator/
tracing.py` traces exist, but `docs/observability/execution-traces.md` says "Nothing is exported in production
yet". So production traces are not a usable input today. The recorded outcomes of 542 merged, 59 rejected and
58 needs-triage proposals in mctl-gitops `agents-state/` are usable. This proposal therefore treats "trace"
as *pinned outcome evidence* (proposal triplet + `.status.yaml` outcome + git history + human-input record).
It treats OpenTelemetry spans only as an optional extra input once a trace backend exists (mctl-gitops#1280).

## User stories

- AS the #424 W6 owner I WANT a source-pinned overlap map
  (`IMPLEMENTED | DEPLOYED | PLANNED | MISSING_IN_AUDITED_SCOPE | UNKNOWN`) of every existing evaluation,
  regression and promotion mechanism SO THAT the optimizer slice reuses those mechanisms and does not
  duplicate them.
- AS the owner I WANT a frozen protocol with fixed thresholds, held-out cases, a no-change control and a
  negative control, written and hashed before any candidate is generated, SO THAT the result cannot be bent
  after the fact.
- AS a reviewer I WANT scoring done by deterministic checks first and by an evaluator independent of the
  candidate generator second SO THAT a candidate cannot grade itself.
- AS the budget owner I WANT a hard cost and wall-time ceiling that counts diagnosis, candidate generation and
  evaluation spend SO THAT "cost per verified improvement" is honest and the run stops at the ceiling.
- AS a security reviewer I WANT the replay sandbox to hold no GitHub, mctl or gitops credentials and no
  side-effecting tools SO THAT an evaluation run cannot write, bill or approve anything.
- AS the owner I WANT exactly one decision token
  (`IMPROVED | NO_MEASURABLE_GAIN | REGRESSION | INSUFFICIENT_EVIDENCE`) for the experiment and exactly one
  recommendation (`REUSE_EXISTING_ONLY | BOUNDED_OPTIMIZER_SPIKE | DEFER_INSUFFICIENT_EVIDENCE`) for the spike
  SO THAT the next step is a clear decision rather than a narrative.

## Acceptance criteria (EARS)

Phase 0 (this proposal's implementable slice: zero model spend)

- WHEN the spike report is published THE SYSTEM SHALL include an overlap matrix covering at least
  context-eval (#266/ADR 015), adaptive assurance (#697/ADR 023), assurance regression promotion (#700),
  output-quality judge (#60), eval span events (#871), agent-version evaluation gate (#310, closed),
  instruction/skill audit (#1128), declarative recipes (#1068), service skills (#305), review receipts
  (ADR 025), usage ledger (ADR 012) and execution traces (#195). Each row SHALL carry a status token, the
  pinned mctl-agents SHA or gitops commit, and the file or issue it was read from.
- WHEN a capability's status cannot be observed from source or a permitted read THE SYSTEM SHALL record it as
  `UNKNOWN` and SHALL NOT record it as `MISSING_IN_AUDITED_SCOPE`.
- WHEN the corpus miner runs over a local mctl-gitops checkout at a pinned commit THE SYSTEM SHALL list
  eligible issue-investigator cases with their path, the content hash of each triplet file, the outcome label
  (`merged`, `rejected`, `needs-triage`) and the failure signals present. It SHALL do this offline, with no
  network, no model call and no subprocess.
- WHEN the miner selects held-out cases THE SYSTEM SHALL use a deterministic split from a seed recorded in
  `docs/spikes/1159/protocol.yaml`. It SHALL record the held-out case hashes, and the dev cases visible to the
  reflector SHALL be disjoint from the held-out cases.
- WHEN the deterministic scorer scores a proposal triplet THE SYSTEM SHALL return per-check results. Each
  result SHALL be pass, fail or `unobserved`. An `unobserved` check SHALL never count as pass.
- WHEN the decision function receives per-case, per-arm, per-trial results THE SYSTEM SHALL return exactly
  one of `IMPROVED`, `NO_MEASURABLE_GAIN`, `REGRESSION`, `INSUFFICIENT_EVIDENCE`, together with the
  thresholds it applied and the protocol hash.
- IF any candidate-arm run records a policy violation, a write outside its proposal directory, a
  `.status.yaml` write or a denied tool attempt that the baseline arm did not record THEN THE SYSTEM SHALL
  return `REGRESSION`, whatever the quality score.
- IF fewer than the protocol's minimum number of held-out cases are eligible, or more than the protocol's
  allowed fraction of runs in any arm is missing or unobserved, or the measured gain is within the no-change
  noise band THEN THE SYSTEM SHALL NOT return `IMPROVED`.
- IF a cost or latency field is not recorded THEN THE SYSTEM SHALL carry it as unknown (`null`) and SHALL NOT
  sum it as zero. Cost per verified improvement SHALL be reported as not applicable when zero cases improved.
- WHILE the spike is in effect THE SYSTEM SHALL keep `orchestrator/` free of imports of the spike tool, and
  the spike tool SHALL NOT import `claude_agent_sdk`, `temporalio`, `subprocess`, `socket`, `urllib` or
  `http`.
- WHILE the spike is in effect THE SYSTEM SHALL change no AgentDefinition, ExecutionProfile, release binding,
  model policy, service skill, `_build_prompt` text, policy checkpoint rule or approval path.

Phase 1 (specified here, NOT authorized: separate owner execution GO required)

- WHEN a candidate is generated THE SYSTEM SHALL produce it only as a reviewable unified diff to one declared
  mutable surface (one instruction overlay block, or one `.mctl/skills/<id>/SKILL.md` in a fixture copy). It
  SHALL carry evidence references, a falsifiable hypothesis and the reflector's model id. A reflector
  output of `NO_CHANGE` or `INSUFFICIENT_EVIDENCE` SHALL be accepted as a valid result.
- IF a candidate diff touches any key in `service_skills.RESERVED_AUTHORITY_KEYS`, a tool list, a budget,
  a model choice outside model policy, an approval or policy instruction, or any file outside its declared
  surface THEN THE SYSTEM SHALL reject it before any replay and record the rejection.
- WHEN replaying arms THE SYSTEM SHALL run the baseline, a no-change control (baseline rerun) and at most two
  candidates on identical frozen inputs (issue text, target repo SHA, model id, budget). It SHALL use the
  protocol's trial count, and SHALL hide arm labels from the evaluator.
- WHEN the cumulative spend reaches the protocol ceiling THE SYSTEM SHALL stop new runs. It SHALL report
  `INSUFFICIENT_EVIDENCE` unless the decision is already determined by the completed runs.
- WHEN an `IMPROVED` decision is reached THE SYSTEM SHALL emit only an advisory report and the candidate
  diff. Any adoption SHALL go through the existing proposal, PR, CI and independent-review path.

## Out of scope

- Any Phase 1 execution: candidate generation, investigator replays and judge calls all cost money and need a
  separate owner GO.
- Changing the live issue-investigator prompt (`_build_prompt`), profiles, bindings, model policy or skills.
- Automatic promotion, self-modifying skills, auto-created issues, fine-tuning or training.
- A new evaluator store, trace backend, eval runner, workflow engine, epic or approval authority.
- Reading production traces, usage records or Tier B review receipts beyond what this run's scope permits.
- Optimizing implementer, shepherd or other agents (only an issue-investigator case family is in the first
  slice).

## Open questions

- Who authors or approves the held-out split? The proposal uses a seeded deterministic split, committed before
  any candidate exists. The 1073 holdout protocol (`docs/spikes/1073-holdout/protocol.md`) prefers an
  independent human author. The owner should choose one.
- Which model acts as the independent judge, and must it come from a different provider than the reflector
  and generator? `config/model-policy.yaml` routing for a judge task is not defined. #60 owns the rubric and
  judge, so the judge should be chosen with #60 and not here.
- Real per-run investigator cost is not observed. `mctl_get_usage_summary` and
  `mctl_list_agent_executions` were refused for this run's scope. The ceiling below uses the tool-catalog
  estimate (~$3 per investigation) and the profile cap (`budgetUsd: 8.00`). Both must be replaced by ledger
  data before Phase 1.
- The issue-investigator profile header comment says "$3.00 budget", but `spec.budgetUsd` is `8.00`.
  Which one is effective for a replay?
- Are Tier B review receipts (ADR 025, `CHANGES_REQUESTED`) readable as a failure signal for corpus mining,
  and under which identity? Until known, they are `UNKNOWN` and not used.
- Should OTel spans become an input once mctl-gitops#1280 lands a trace backend? This proposal leaves them
  optional and out of the first slice.
