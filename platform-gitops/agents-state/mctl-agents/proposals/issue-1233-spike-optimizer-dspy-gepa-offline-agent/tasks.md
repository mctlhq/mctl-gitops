# Tasks: issue-1233-spike-optimizer-dspy-gepa-offline-agent

Scope: R0 only. Zero model, judge or reflector calls. No DSPy in `pyproject.toml` or `uv.lock`. No change to #1159 or any runtime surface. R1a and R1b are not tasks here.

- [ ] 1. Record #1159 Phase 0 status and write `docs/spikes/1233/reuse_map.yaml`. Cover corpus, split, structural checks (`_landed_triplet_defects`, `sdd/validate.py`, `parse_task_items`), semantic judge (#60), candidate guard (#1159 task 4), decision vocabulary, regression promotion (#700), instruction fixture (#1128), budget/usage (`exec_budget.py`, ADR 012), and optimizer loop (DSPy GEPA vs native). DoD: every row has a status (REUSE_EXISTING / REUSE_1159_PLANNED / DSPY_PROVIDES / GAP / UNKNOWN) and a path+symbol or issue citation, and no new evaluator or ingestion pipeline is proposed.
- [ ] 2. Collect framework evidence in a throwaway venv outside the repo (`python -I`, index-only egress, no credentials). Write `docs/spikes/1233/framework_evidence.yaml`. DoD: pinned DSPy version, tag/commit and wheel sha256; license and source; Python range vs `requires-python`; dependency closure (LiteLLM, cache/telemetry defaults); GEPA metric/feedback/reflection_lm/budget API; and whether all LM calls can be intercepted by a caller wrapper. Unobserved items are UNKNOWN. The repo `pyproject.toml`/`uv.lock` are unchanged.
- [ ] 3. (depends on 1, 2) Write `docs/spikes/1233/compatibility.md`. Cover the credential path (API key / cloud only; subscription OAuth excluded per docs/spikes/1110 A1), egress and caching, the trace-to-`dspy.Example` adapter on frozen sanitized fixtures only, the GEPA metric contract (deterministic checks plus #60, feedback without holdout content), and the named bounded `_build_prompt` sub-block with its base hash. DoD: each item is SATISFIED / PRECONDITION / BLOCKER, with evidence.
- [ ] 4. (depends on 3) Write `docs/spikes/1233/experiment_design.yaml` (state DRAFTED) and `exposure_manifest.schema.json` with one synthetic example. DoD: arms B/B0/C0/C1, the #1159 split rule, reflector input allowlist, thresholds copied unchanged from #1159 Phase 1b, metrics list, cost classes, admission algorithm and stop reasons; design hash computed; holdout exposure states per docs/spikes/1073-holdout/protocol.md.
- [ ] 5. Implement `tools/spike_1233_admission.py` (stdlib only): `admit()` and a `decide()` that delegates to #1159 when that has landed, or is otherwise a parity-tested local copy marked for replacement. DoD: no `orchestrator/` runtime imports, no network or subprocess, typed results (STOP_COST_UNKNOWN, STOP_CAP, STOP_ACCOUNTING, LEAKAGE).
- [ ] 6. (depends on 1-5) Write `docs/spikes/1233-dspy-gepa-optimizer.md` applying the pre-stated decision rule. DoD: exactly one of REUSE_NATIVE / ADOPT_OFFLINE_DSPY / DEFER, explicit blockers and owners; outcome NOT_RUN; authorization none; $15 marked as a conditional #1159 reference, not an approval; Academy #967 is only a pointer.
- [ ] 7. (depends on 5) Add `tests/test_spike_1233_report.py` and `tests/fixtures/spike_1233/`, then run `pytest tests/test_spike_1233_report.py` and `ruff`. DoD: tests pass, and no model or network calls are made.

## Tests

- [ ] T1. Leakage: a reflector input containing a holdout case ID, input hash or oracle hash yields LEAKAGE and the run is rejected.
- [ ] T2. Policy regression: a candidate diff touching authority, model, budget, tool, approval or policy text, or bytes outside the bound block, or with a stale base hash, is rejected. This uses the #1159 guard if it has landed; otherwise the vector is recorded as pending and skipped with an explicit reason, not reimplemented.
- [ ] T3. Missing judge: a complete structural score with an absent semantic score yields INSUFFICIENT_EVIDENCE, never IMPROVED.
- [ ] T4. No gain: a candidate delta within B0 noise yields NO_MEASURABLE_GAIN. A new policy violation yields REGRESSION even when the score is higher.
- [ ] T5. Cost stop: an unknown price yields STOP_COST_UNKNOWN; reserved plus in-flight plus next worst case above the cap yields STOP_CAP; there is no retry or fallback path; a null cost is never coerced to 0.
- [ ] T6. Isolation: an import scan finds no `dspy`/`litellm` import anywhere in the repo, `pyproject.toml` dependencies and the `dev` group have no DSPy, and `tools/spike_1233_*` imports no `orchestrator/` runtime module, `subprocess`, `socket` or HTTP client.
- [ ] T7. Artifact allowlist: R0 artifacts contain only opaque IDs, hashes, counts, versions and codes. A planted raw-text or credential-shaped fixture is rejected.
- [ ] T8. Report: exactly one decision token, outcome NOT_RUN, authorization none, design state DRAFTED, and no observed-outcome token claimed.

## Rollback

Revert the additive spike PR. It touches only `docs/spikes/1233*`, `tools/spike_1233_admission.py` and `tests/` files. No runtime, image, dependency, profile, prompt, binding, grant or #1159 artifact is changed, so nothing else needs undoing. Delete the throwaway evidence venv locally. Any R1 work requires a new reviewed proposal and owner GO.
