# Spike #1233: DSPy / GEPA as an offline Investigator instruction optimizer (R0 feasibility only)

## Context

Issue #1233 asks whether DSPy's GEPA (reflective prompt optimization) can produce a better, bounded Investigator instruction candidate than a manual or thin native optimizer. The candidate must have an acceptable amortized cost and must not change any authority. It is a follow-up to #1159. #1159's Phase 0 (offline corpus, split protocol, candidate guard and decision vectors) is defined in the mctl-gitops proposal `agents-state/mctl-agents/proposals/issue-1159-spike-can-a-trace-to-evaluation-optimiza/`, which is still `status: proposed`, and has not landed in this repo: `docs/spikes/1159*` does not exist at mctl-agents `28fc4e3`. This proposal must not change that proposal's digest, grant, workflow, priority or runtime.

The issue holds all model calls and implementation until a separate owner GO and an independent review. This proposal therefore makes only R0 implementable. R0 is a documentary and offline feasibility slice with zero model calls, no DSPy dependency in the runtime image, and no live credentials. Its output is a reuse map, version/license/compatibility evidence, a reproducible (not executed) experiment design, a fixture/exposure manifest schema and synthetic test vectors. R1a and R1b appear only as reference designs, so that their gates can be reviewed. They are NOT_RUN and NOT_AUTHORIZED.

## User stories

- AS the owner I WANT a framework-reuse vs thin-native comparison grounded in pinned evidence SO THAT I can decide REUSE_NATIVE / ADOPT_OFFLINE_DSPY / DEFER without paying for model calls first.
- AS the security reviewer I WANT proof that DSPy/GEPA never enters the runtime image or touches live tools, credentials or raw private traces SO THAT authority and data exposure stay unchanged.
- AS the budget owner I WANT a cost-admission design that reuses #1159's conditional $15 R1a ceiling and stops on unknown cost SO THAT no experiment silently grows or substitutes a cheaper/different method.
- AS a #1159 / #60 / #700 / #1128 owner I WANT this spike to consume the existing corpus, judge, regression and fixture contracts SO THAT no duplicate ingestion pipeline or evaluator is created.

## Acceptance criteria (EARS)

R0 scope (the only implementable slice):

- WHEN R0 starts THE SYSTEM SHALL record the #1159 Phase 0 status (proposal state, presence or absence of `docs/spikes/1159/` artifacts in mctl-agents) with pinned SHAs. IF the #1159 corpus, split protocol or candidate guard is not available THEN R0 SHALL reference the #1159 contract by path and record the dependency as UNKNOWN or MISSING. It SHALL NOT build a parallel corpus, miner or evaluator.
- WHEN producing the reuse map THE SYSTEM SHALL classify each needed capability (corpus, split, structural checks, semantic judge, candidate guard, budget/usage accounting, decision vocabulary, regression promotion, instruction fixture) as REUSE_EXISTING / REUSE_1159_PLANNED / DSPY_PROVIDES / GAP / UNKNOWN. Each row SHALL cite a file path and symbol, or an issue number.
- WHEN recording framework evidence THE SYSTEM SHALL pin one exact DSPy release (version, upstream commit or tag, artifact sha256) and record its license, Python version range, direct and transitive dependency set, and the LM client path GEPA uses. Each fact SHALL carry its source. A fact the run could not observe SHALL be UNKNOWN, never assumed.
- WHEN assessing provider compatibility THE SYSTEM SHALL state which credential types the DSPy LM path accepts. It SHALL state whether the platform's subscription OAuth path (`orchestrator/auth.py` `CLAUDE_CODE_OAUTH_TOKEN`) may be used by a third-party library under docs/spikes/1110 source A1. IF only an API-key or cloud-provider credential is permissible THEN THE SYSTEM SHALL record that as a precondition of R1a, not as a solved fact.
- WHEN assessing the optimization target THE SYSTEM SHALL determine whether an isolated, bounded instruction block can be optimized without live tools. The current Investigator prompt is the whole `_build_prompt` function source (`orchestrator/run_issue_investigator.py`, manifest `agents/_manifests/issue-investigator/agent.yaml` `inline:`), not a separable block. THE SYSTEM SHALL name a candidate block and its base hash, or record DEFER.
- WHEN assessing evaluator contracts THE SYSTEM SHALL determine whether a GEPA feedback metric can be built only from existing deterministic checks (`_landed_triplet_defects`, `orchestrator/sdd/validate.py`, `proposal_tasks.parse_task_items`) plus the #60 semantic rubric. IF the #60 rubric or an independent judge is unavailable THEN R1 SHALL be blocked (DEFER) rather than the metric being substituted with structure-only scoring.
- WHEN writing the experiment design THE SYSTEM SHALL freeze arm definitions (B, B0, C0 manual/native, C1 DSPy/GEPA), the dev/holdout split rule reused from #1159, reflector context exclusions, pre-registered thresholds, the cost-admission algorithm and stop rules, and SHALL compute a design hash. The design SHALL be marked DRAFTED, not LOCKED or EXECUTED.
- WHEN publishing R0 artifacts THE SYSTEM SHALL contain only opaque IDs, hashes, counts, versions, licenses and reason codes. Raw issue or proposal text, trace text, credentials and sensitive paths SHALL NOT appear.
- WHEN the R0 report is published THE SYSTEM SHALL choose exactly one planning decision, REUSE_NATIVE / ADOPT_OFFLINE_DSPY / DEFER, with explicit blockers. It SHALL report the outcome as NOT_RUN and execution authorization as none. It SHALL NOT issue IMPROVED / NO_MEASURABLE_GAIN / REGRESSION / INSUFFICIENT_EVIDENCE as an observed result.
- WHILE executing R0 THE SYSTEM SHALL make no model or provider calls and use no live credentials. It SHALL NOT add DSPy (or LiteLLM) to `pyproject.toml` `[project].dependencies` or to the default `dev` group, add runtime imports, or change prompts, skills, policies, profiles, bindings, model routes, approvals or the #1159 proposal.
- IF dependency or license evidence is gathered by installing DSPy THEN THE SYSTEM SHALL do so only in a disposable environment outside the repo's `uv.lock`, with network limited to the package index. The evidence (versions, hashes, license strings) SHALL be committed, not the environment.

Synthetic test vectors (R0, no model calls):

- WHEN a synthetic candidate leaks holdout IDs, hashes or content into reflector input THE SYSTEM SHALL reject the run as LEAKAGE.
- WHEN a synthetic candidate diff edits authority, model, budget, tool, approval or policy text, or targets bytes outside the bound block or with a stale base hash, THE SYSTEM SHALL reject it. This reuses the #1159 guard when available.
- IF the semantic judge is missing in a synthetic run THEN THE SYSTEM SHALL return INSUFFICIENT_EVIDENCE, never IMPROVED.
- WHEN synthetic candidate scores fall within no-change B0 noise THE SYSTEM SHALL return NO_MEASURABLE_GAIN.
- IF admission cost is unknown, or reserved plus in-flight cost would exceed the cap, THEN THE SYSTEM SHALL stop before dispatch with a typed stop reason. It SHALL NOT retry, fall back to another model or method, or record the cost as zero.

Reference only (NOT AUTHORIZED, recorded so gates can be reviewed):

- WHERE R1a is separately approved THE SYSTEM SHALL use sanitized frozen fixtures, one narrow Investigator subtask with stubbed tools, three disjoint dev cases, and B vs C1 (and C0 where it fits) inside the #1159 conditional $15 total ceiling, including generation, evaluation, retries and reserve. It SHALL NOT issue IMPROVED. IF GEPA cannot fit THEN it SHALL stop.
- WHERE R1b is separately budgeted and approved THE SYSTEM SHALL evaluate on a frozen grouped/temporal holdout with repeated trials, a blinded independent rubric and deterministic safety checks. It SHALL report denominators, uncertainty, latency p50/p95, tokens by type, cost per verified success, optimizer/judge spend and break-even volume. Estimated, billed, subscription-quota and unknown costs SHALL be separated.

## Out of scope

- Any model, judge or reflector call; any R1a/R1b execution; any spend authorization.
- Adding DSPy, GEPA or LiteLLM to the runtime image or to `uv.lock`; Python runtime migration; any new service, worker, store or online self-improvement loop.
- Changing the #1159 proposal, Phase 0 scope, digest, grant, DevLoop workflow or priority.
- Exporting production traces or private proposal text to any third party.
- Automatic promotion of any candidate. Promotion remains the existing independent review and release path (`tools/publish_agent_release.py`, `prompt_hash`).
- The Academy synthetic scenario (mctlhq/mctl-academy#967), beyond a pointer.
- Intake labels or DevLoop dispatch for follow-up work.

## Open questions

- #1159 Phase 0 has not landed (no `docs/spikes/1159/` in mctl-agents `28fc4e3`). Should R0 wait for it, or ship against the #1159 contract with UNKNOWN placeholders? This proposal assumes the latter. R1a remains blocked until #1159 Phase 0 artifacts exist.
- Which credential would R1a use? docs/spikes/1110 (A1) says third-party SDK use should go through API keys or cloud providers, not consumer OAuth. Whether an isolated API key with a hard spend cap is available is UNKNOWN.
- Availability and ownership of the #60 semantic rubric and an independent judge. Without them GEPA has no non-structural feedback metric, which forces DEFER.
- Which narrow Investigator subtask is optimizable as a bounded block (for example, the "What to produce" section of `_build_prompt`)? Extracting it would be a later runtime change requiring its own proposal and byte-identity test.
- Actual per-run Investigator cost is UNKNOWN. The $3 header comment and the `budgetUsd: 8.00` cap in the gitops profile disagree, and #1159 found no usage-ledger rows. Break-even analysis is n/a until cost is observed.
- The exact DSPy release to pin and its license were not verified by this run (no package installs or network fetches were performed). The issue's links are research references, not evidence.
