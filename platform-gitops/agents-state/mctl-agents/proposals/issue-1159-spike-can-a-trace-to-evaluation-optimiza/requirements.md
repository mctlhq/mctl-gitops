# Spike #1159: Offline evidence for governed DevLoop instruction optimization

## Context

Owner GO_RESEARCH on 2026-12-08 authorized investigation only. This AMEND addresses [advisory review](https://github.com/mctlhq/mctl-agents/issues/1159#issuecomment-7531578713) with Phase 0 as the only proposed implementation slice, still subject to independent review and fresh human approval. Phase 1a/1b remain NOT_RUN and NOT_AUTHORIZED. No grant, priority, release or production change is authorized by this amendment.

Reuse .github#424 W6, agents#60/#700/#1128/#1068 and existing context, assurance, SDD and usage contracts. Investigator's pinned inventory is retained in design.md; refresh its source and deployed-state claims. The historical directory counts (542 merged, 59 rejected, 58 needs-triage across services; 203 mctl-agents proposal dirs at the earlier inventory) are not eligible cases or quality labels. Workflow disposition is not Investigator quality. Production trace availability and actual investigator cost are UNKNOWN until independently observed; do not use either as a prerequisite for the offline feasibility inventory. Admin ledger query since 2026-12-01 grouped by execution_id found no matching rows, not zero spend.

## User stories

- AS the owner I WANT a trustworthy provenance and eligibility inventory SO THAT amended proposals and operational failures are not mislabeled as low-quality original outputs.
- AS a reviewer I WANT structural checks reused from existing contracts and an independent, leakage-controlled evaluation protocol SO THAT a candidate cannot grade itself or overfit the held-out set.
- AS the budget owner I WANT a staged feasibility plan with a hard admission ceiling and explicit unknowns SO THAT no paid experiment is started or silently enlarged.
- AS the security reviewer I WANT offline read-only tooling and fail-closed candidate validation SO THAT no proposal content grants authority or is exposed outside its permitted scope.

## Acceptance criteria (EARS)

Phase 0 only: no additional evaluator/model calls; ordinary engineering/CI/implementer resource use is not claimed to be free.

- WHEN inventory is refreshed THE SYSTEM SHALL cover context eval #266, adaptive assurance #697, regression #700, judge #60, eval events #871, release evaluation #310, instructions #1128, recipes #1068, skills #305, review receipts ADR 025, usage ADR 012 and traces #195 with pinned evidence and IMPLEMENTED / DEPLOYED / PLANNED / MISSING_IN_AUDITED_SCOPE / UNKNOWN; absence in audited scope requires recorded search paths and terms, and closed issues alone prove nothing.
- WHEN mining a pinned offline history manifest THE SYSTEM SHALL distinguish first landed Investigator triplet, amended versions, final workflow disposition and execution outcome, with provenance for original issue/repo/context/prompt/model versions where available and explicit UNKNOWN otherwise. Directory-at-HEAD alone SHALL NOT establish original output; missing or ambiguous lineage SHALL be excluded from quality comparisons with counted reasons.
- WHEN classifying cases THE SYSTEM SHALL record workflow disposition separately from reason (quality defect, scope/priority/owner decision, infra/review/implementation failure, unknown) and separate independent quality evidence; unknown SHALL NOT be treated as negative. Report eligible/excluded counts and coverage by cohort, reason and version; no causal inference from workflow status.
- WHEN publishing Phase 0 artifacts THE SYSTEM SHALL output only allowlisted opaque identifiers, hashes, counts and reason codes; omit raw proposal/issue text, credentials, sensitive paths or metadata, and keep any restricted input manifest outside published artifacts.
- WHEN preparing the split THE SYSTEM SHALL group canonical issue/reinvestigation lineage and related/near-duplicate cases before deterministic stratification; use time separation where feasible, freeze case universe, input and oracle hashes, access/exposure record and split before candidate generation. Missing independence SHALL be labeled UNKNOWN or EXPOSED, not independent. No held-out content or labels available to reflector; changed candidates require fresh holdout.
- WHEN scoring structure THE SYSTEM SHALL reuse compatible pure validation functions/adapters or parity-tested narrow checks; distinguish spec/delta validation from triplet validation, context retrieval from outcome scoring, and pass/fail/unobserved. Structural correlation with workflow state is descriptive only and neither necessary nor sufficient for semantic quality.
- WHEN testing candidate validation THE SYSTEM SHALL bind the exact base digest, canonical declared path, parsed patch and resulting bytes to one bounded mutable block, reject ambiguous/deletion-of-protection or unsafe paths and authority edits, and label keyword screening heuristic; runtime authority must be enforced independently. Only synthetic candidate tests, no real generation or replay in Phase 0.
- WHEN testing decision logic THE SYSTEM SHALL use synthetic vectors to preserve REGRESSION / NO_MEASURABLE_GAIN / INSUFFICIENT_EVIDENCE / IMPROVED semantics for the future confirmatory protocol. Phase 0 and Phase 1a SHALL NOT issue IMPROVED; missing coverage or cost SHALL NOT be converted to zero; no improvement cost denominator means n/a.
- WHEN publishing the report THE SYSTEM SHALL choose exactly one planning recommendation REUSE_EXISTING_ONLY / BOUNDED_OPTIMIZER_SPIKE / DEFER_INSUFFICIENT_EVIDENCE, grounded in eligible data and reuse findings, with explicit blockers; all three remain valid. Phase 1 remains NOT_RUN and execution authorization none.
- WHILE executing Phase 0 THE SYSTEM SHALL have no network/provider calls, subprocess, runtime replay wiring, live credentials or production access in the offline tooling; no runtime imports of the spike; no changes to prompts, skills, policies, bindings, model routes or approval paths.

## Out of scope

Phase 1a/1b execution, provider calls, real candidate generation, replay harness integration, automatic promotion, new evaluator framework/store, trace backend, runtime or approval authority. No private historical excerpts sent to any provider. Phase 1a proposal ceiling $15 is conditional, not authorized; Phase 1b has no approved budget. Existing governance and release gates remain mandatory.

## Open questions

Independent holdout author and exposure proof under 1073; #60 rubric/independent judge availability; eligible historical lineage and quality-label coverage; effective provider model/budget/quota and usage accounting; review receipt access; current trace deployment. Missing answers block the corresponding future stage, not authorization to invent data or widen access.
