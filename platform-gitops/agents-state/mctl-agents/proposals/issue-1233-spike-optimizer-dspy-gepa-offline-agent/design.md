# Design: issue-1233-spike-optimizer-dspy-gepa-offline-agent

## Current state

Source pinned: mctl-agents `main` at `28fc4e3e47c06fc7d03177c7689181d37d9102df` (2026-12-23). The mctl-gitops checkout was read at `0b5d1ad`.

### What an optimizer would act on

| Concern | Where it lives today | Relevance to DSPy/GEPA |
|---|---|---|
| Investigator instruction | `orchestrator/run_issue_investigator.py` `_build_prompt` (L2148), a single f-string builder with optional context/skills/capability/human-input sections. Its full source is recorded as `prompt_template=inspect.getsource(_build_prompt)` (L2843). `agents/_manifests/issue-investigator/agent.yaml` L28-31 declares `inline: orchestrator/run_issue_investigator.py:_build_prompt`. The target repo's CLAUDE.md is also part of the prompt surface. | There is no isolated instruction block. GEPA optimizes the instruction strings of `dspy.Predict`/`Signature` modules. Mapping it onto `_build_prompt` requires a named sub-block with a base hash. R0 must identify the block; extracting it is a later, separately reviewed runtime change. |
| Execution model | `claude-agent-sdk==0.2.201` (`pyproject.toml` L58) runs an agentic loop with tools (Read/Grep/Bash/Write) against a read-only clone. | DSPy modules are not tool-using Claude Code sessions. Optimization is only meaningful on a narrow, non-agentic subtask with stubbed or frozen tool context. This is the issue's "same task model/context/tools (stubbed)". |
| Credentials | `orchestrator/auth.py` L4-5, L49-50: `CLAUDE_CODE_OAUTH_TOKEN` (Pro/Max) or `ANTHROPIC_API_KEY`. | GEPA calls a task LM and a reflection LM through DSPy's own LM client, not through claude-agent-sdk. `docs/spikes/1110-subscription-backed-inference-research.md` source A1: third-party Agent SDK or library use should go through API keys or supported cloud providers, not consumer OAuth. Subscription quota is therefore not a usable R1 funding path without a separate decision. |
| Runtime dependencies | `pyproject.toml` `[project].dependencies` (L57-70) is a deliberately pinned list. `uv.lock` pins transitive packages. The `dev` group (L81-87) is installed by default, and the image uses `uv sync --frozen --no-dev`. | DSPy must stay out of both lists. R0 gathers evidence in a disposable env. A future R1 would use a separate, non-default group or a separate lock, never the runtime image. |
| Deterministic triplet checks | `run_issue_investigator.TRIPLET` (L475), `_landed_triplet_defects` (L656), `orchestrator/sdd/validate.py`, `orchestrator/proposal_tasks.py` `parse_task_items`. | Structural component of a GEPA metric. #1159 notes these are structural only, not semantic quality. `run_issue_investigator` is a heavy import, so it needs a parity-tested pure adapter (the #1159 design). |
| Candidate validation pattern | `orchestrator/assurance_adaptive.py` `ProbeCandidate` (L223), `validate_candidate` (L425). Closed-shape candidates are rejected rather than trimmed. | Pattern for validating a GEPA-proposed instruction before any evaluation. #1159 Phase 0 task 4 owns the concrete guard (base digest, path, single block, authority edits). |
| Typed stop vocabulary | `orchestrator/assurance_harness.py` L82-88+ (`STOP_COMPLETED`, `STOP_SCENARIO_INVALID`, ...). | Style reused for cost and leakage stop reasons. |
| Budget / usage | `orchestrator/exec_budget.py`, `orchestrator/usage_ledger.py` (ADR 012: calculated cost is not invoice cost). | Estimated, billed and quota costs stay separate. The R1 admission algorithm reserves worst case before dispatch. |
| Retrieval eval | `orchestrator/context_eval.py` (ADR 015). | Retrieval metric only. It is not an output-quality metric and is not a GEPA feedback source. |
| Spike conventions | `docs/spikes/<n>-*.md` plus `docs/spikes/<n>/` artifacts. Offline tools such as `tools/spike_918_finding_oracles.py`. Tests such as `tests/test_spike_*_report.py`. The holdout protocol is `docs/spikes/1073-holdout/protocol.md`. `experiments/` holds disposable harnesses (`sandbox-runtime-881`, `portable-runtime-rs`). | R0 follows the docs/spikes, tools and tests pattern. If R1 is ever authorized, its harness belongs under `experiments/`, isolated from `orchestrator/`. |

### #1159 relationship

`agents-state/mctl-agents/proposals/issue-1159-spike-can-a-trace-to-evaluation-optimiza/` (status `proposed`, updated 2026-12-07) is the Phase 0 contract the issue refers to. It covers the history manifest and eligibility, the grouped/temporal split, the structural adapters, the synthetic candidate guard, the decision vectors (REGRESSION / NO_MEASURABLE_GAIN / INSUFFICIENT_EVIDENCE / IMPROVED), and the conditional $15 Phase 1a ceiling. None of its artifacts exist in mctl-agents yet: `docs/spikes/1159*` is absent at `28fc4e3`. This spike consumes those contracts and adds only the framework question: DSPy/GEPA vs a thin native reflect-and-rewrite loop. Sibling #1156 (meta-harness, proposed) and #1101 (observability baseline, proposed) are coordinated by citation only.

### Deployed state checked

- `$MCTL_GITOPS_ROOT/agent-platform/execution-profiles/issue-investigator-default/profile.yaml`: `network: approved-providers-only` (L90), `budgetUsd: 8.00` (L94), `timeoutSeconds: 7200` (L95), model via `legacyEnvOverride: ISSUE_INVESTIGATOR_MODEL` (L49). The header comment (L2) still says "$3.00 budget". Recorded as an inconsistency, not an observed cost.
- `$MCTL_GITOPS_ROOT/agents-state/mctl-agents/proposals/issue-1159-*/.status.yaml`: `status: proposed`. Same for `issue-1156-*` and `issue-1101-*`.
- mctl MCP tools: not called in this run. Usage-ledger, registry and execution reads were refused as outside investigate scope in the #1159 run, and per-run Investigator cost remains UNKNOWN. This is "not observed", not "zero".
- DSPy/GEPA release, license and dependency closure: not observed. No network fetch or install was performed in this run.

## Proposed solution

### R0 deliverables (only implementable slice; zero model calls)

1. `docs/spikes/1233/reuse_map.yaml` maps each capability the experiment needs to REUSE_EXISTING / REUSE_1159_PLANNED / DSPY_PROVIDES / GAP / UNKNOWN, citing a path and symbol or an issue. Expected rows:
   - corpus/split: #1159
   - structural metric: `_landed_triplet_defects` via the #1159 adapter
   - semantic metric: #60, likely UNKNOWN
   - guard: #1159 task 4
   - decision vocabulary: #1159
   - regression promotion: #700
   - instruction before/after fixture: shared with #1128
   - budget: `exec_budget` / ADR 012
   - optimizer loop: DSPy provides `dspy.GEPA` (reflection plus Pareto candidate pool); the native alternative is a ~200-line reflect-rewrite-validate loop
2. `docs/spikes/1233/framework_evidence.yaml` holds the pinned DSPy release (version, tag/commit, wheel sha256), license string and its source, Python range vs `requires-python`, the dependency closure (notably LiteLLM, and whether it pulls network telemetry or caching defaults), the GEPA API surface used (metric with textual feedback, `reflection_lm`, budget knobs such as max metric calls), and whether a caller-supplied LM can enforce a hard token or call cap. It is collected in a throwaway venv outside the repo (`python -I`, index-only egress). Any unobserved fact is UNKNOWN.
3. `docs/spikes/1233/compatibility.md` covers:
   - Provider/credential compatibility: DSPy LM via LiteLLM to Anthropic needs an API key; subscription OAuth is excluded per 1110 A1.
   - Egress: provider-only, plus disabling LiteLLM/DSPy caches and telemetry.
   - Trace adapter: frozen sanitized fixture to `dspy.Example`, with no live traces.
   - Evaluator contract: a GEPA metric returns score plus feedback text. The feedback must be derivable without exposing holdout content and must come from deterministic checks plus the #60 rubric.
   - Bounded block: name the `_build_prompt` sub-block, for example the "What to produce" section, and its base hash.
4. `docs/spikes/1233/experiment_design.yaml` (DRAFTED, hashed) covers:
   - Arms: B (current), B0 (no-change re-run, noise floor), C0 (manual/native rewrite), C1 (GEPA).
   - One narrow subtask with stubbed tools and the #1159 split. Dev-only selection for R1a; a frozen grouped/temporal holdout for R1b.
   - Reflector input allowlist (dev cases only; no holdout IDs or hashes or lookup paths).
   - Pre-registered thresholds copied from #1159 Phase 1b, not relaxed.
   - Metrics list (denominators, uncertainty, p50/p95 latency, tokens by type, cost per verified success, optimizer and judge spend, break-even volume).
   - Cost classes: estimated / billed / quota / unknown.
   - The admission algorithm (below).
5. `docs/spikes/1233/exposure_manifest.schema.json` defines a fixture and exposure manifest: opaque case ID, input and oracle hashes, split membership, exposure state (INDEPENDENT / EXPOSED / UNKNOWN per 1073), sanitization record. It is a schema plus a synthetic example only.
6. `tools/spike_1233_admission.py` is a pure, stdlib-only module: `admit(cap, reserved, in_flight_worst_case, next_call_worst_case | None) -> Admit | Stop`, and `decide(...)` delegating to the #1159 decision function when landed, otherwise a local copy marked for replacement with a parity test. It has no imports from `orchestrator/` runtime modules, no network and no subprocess. If #1159's guard has landed, it is reused; otherwise candidate-guard vectors are recorded as pending #1159 and not reimplemented.
7. `tests/test_spike_1233_report.py` plus `tests/fixtures/spike_1233/` provide synthetic vectors (see tasks).
8. `docs/spikes/1233-dspy-gepa-optimizer.md` is the report. It summarizes the reuse map, evidence and blockers and gives exactly one decision (REUSE_NATIVE / ADOPT_OFFLINE_DSPY / DEFER). The outcome is NOT_RUN and the authorization is none.

Decision rule (pre-stated so the report cannot cherry-pick):
- **DEFER** if any of these hold: #1159 corpus/split missing, #60 judge missing, no permissible credential with a hard cap, no bounded block, or license/egress incompatible.
- **ADOPT_OFFLINE_DSPY** only if the framework evidence is complete, the license is compatible, the LM path can be hard-capped and egress-limited, and GEPA saves material code over the native loop (reflection, Pareto pool, budget knobs).
- **REUSE_NATIVE** otherwise, for example when DSPy's dependency closure or uncappable calls outweigh the ~200-line native loop.

### Cost admission (design only; used by R1 if ever approved)

Before every call, the worst-case cost of the call (max input plus max output tokens at list price, or the quota-unit equivalent) is atomically reserved against the cap. That cap is the #1159 $15 R1a total, covering generation, evaluation, reflection, retries and reserve. An unknown price or quota rate means STOP_COST_UNKNOWN. A reservation over the cap means STOP_CAP. Accounting failure means STOP_ACCOUNTING. There are no automatic retries and no model or method fallback. When GEPA's own budget knob cannot be mapped to a hard call ceiling, the R1 harness wraps the DSPy LM so that the wrapper enforces admission. If that wrapper cannot intercept every call (reflection included), the decision is DEFER.

### R1a / R1b (reference only, NOT AUTHORIZED)

As in the issue and #1159: R1a uses 3 dev cases, B vs C1 (plus C0 if it fits), one narrow subtask and stubbed tools, with no IMPROVED verdict. R1b uses a frozen holdout, repeated trials, a blinded independent rubric, deterministic safety checks and full reporting. Any harness lives under `experiments/dspy-gepa-1233/` with its own lockfile and an isolated API key. The output is a bounded instruction diff pinned to the base hash, routed through the existing review/release path. Each stage needs its own owner GO and independent review.

## Alternatives

- **Thin native optimizer only (skip DSPy evaluation).** Lowest dependency risk, but the issue explicitly asks for the framework-vs-native comparison. R0 keeps the native loop as the C0 arm and as the REUSE_NATIVE outcome, so it is evaluated rather than presumed.
- **Add DSPy as a dev/runtime dependency and prototype directly.** Dropped: it violates the HOLD, the dependency boundary in `pyproject.toml`, and the no-model-calls R0 constraint.
- **Optimize the full agentic Investigator run end-to-end with DSPy.** Dropped: DSPy modules do not drive claude-agent-sdk tool loops. Live tools violate the boundary, and per-case cost (budget cap $8) would exceed the $15 R1a ceiling after about two cases.
- **Merge this into #1159.** Dropped: the issue says not to alter #1159's digest or scope. A separate proposal keeps the framework question independently reviewable.

## Platform impact

- Additive docs, schema, a stdlib-only offline tool and tests. No runtime import, image, dependency, lockfile, profile, prompt, skill, policy, binding or workflow change. No new service.
- No migration and no backward-compatibility impact. CI cost is a few pure unit tests.
- Risks and mitigations:
  - Duplicate evaluator drift with #1159: reuse by import or parity test, and record local copies as pending replacement.
  - Accidental DSPy import: an import-scan test over `tools/spike_1233_*` and `orchestrator/`.
  - Misreading the report as authorization: NOT_RUN and authorization none are asserted by test.
  - Leakage of private text: allowlist-only artifact test.
- The `uv.lock`/`pyproject.toml` diff must be empty, and a test enforces it.
