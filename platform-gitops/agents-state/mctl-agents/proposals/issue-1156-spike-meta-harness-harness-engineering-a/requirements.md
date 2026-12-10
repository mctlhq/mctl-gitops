# Spike #1156: Harness engineering architecture gap analysis (Omnigent, ACP, Symphony vs MCTL)

## Context

Issue mctlhq/mctl-agents#1156 is a P2 research spike under mctlhq/.github#437 (P0 long-running
autonomous execution). The owner gave a GO on 2026-12-01 for one Investigator run and an
evidence-backed architecture gap analysis. The spike is not an implementation. It must
compare the patterns in Barbaste et al., "Harness Engineering: Anatomy, Architecture, and
Evolution of Coding Agents -- A Source-Code Study of Eleven Systems" (arXiv:2609.00006)
with what MCTL already has. It must also look at the Omnigent meta-harness
(omnigent-ai/omnigent), the Agent Client Protocol (ACP), OpenAI Symphony (SPEC.md) and the
Claude Code / Codex app-server surfaces. The spike ends with exactly one disposition:
`REUSE_EXISTING`, `ADOPT_COMPONENTS`, `NATIVE_ADAPTER` or `DEFER`.

This matters because MCTL already owns a durable control plane: the Temporal DevLoop in
`orchestrator/temporal/workflows/dev_loop.py`, the ADR 014 policy checkpoint, ADR 010
lifecycle ownership, ADR 011 budgets and identity, ADR 018 evidence and ADR 025 review
receipts. It runs a single in-process native harness, the Claude Agent SDK built in
`orchestrator/options.py` and pinned at `claude-agent-sdk==0.2.174` in `pyproject.toml`.
Adopting a meta-harness without that baseline map risks a second orchestration engine, a
second policy authority or duplicated registry, grant and evidence paths, and the issue
forbids all of these. This proposal follows the existing docs-only spike convention
(`docs/spikes/875-gh-aw-guardrail-comparison.md` with `tests/test_spike_875_report.py`,
and `docs/spikes/746-portable-runtime.md`). It produces a pinned, reviewable report, its
machine-readable matrices and a guard test, and stops at `proposed` for a human decision.

## User stories

- AS the #437 owner I WANT a paper-to-MCTL traceability matrix for every source-defined
  pattern, recommendation and all seven subsystems SO THAT I can tell which gaps are real
  rather than parity-driven.
- AS a platform architect I WANT an Omnigent anatomy verified against pinned source, not
  vendor claims SO THAT I know which of its components could be reused alone without
  duplicating registry, grants, worker, routing, lifecycle or evidence.
- AS a security reviewer I WANT a responsibility and boundary matrix with a threat model
  and credential scope per harness option SO THAT any later adapter cannot widen credential
  or egress exposure.
- AS a reviewer I WANT a cross-harness conformance fixture design and decision rubric,
  with planned tests kept apart from measured evidence, SO THAT a later live evaluation
  has fixed pass/kill criteria before it runs.
- AS the roadmap owner I WANT a roadmap delta mapped to exact existing issues, with no
  duplicates and no tickets auto-created, SO THAT this spike adds no unowned work.

## Acceptance criteria (EARS)

- WHEN the spike report `docs/spikes/1156-meta-harness-gap-analysis.md` is produced THE
  SYSTEM SHALL contain exactly one `STATUS:` line whose value is `DRAFT` or one of
  `REUSE_EXISTING`, `ADOPT_COMPONENTS`, `NATIVE_ADAPTER`, `DEFER`.
- WHEN the report's recommendation section is written THE SYSTEM SHALL name exactly one
  recommended disposition token and justify it against the rubric in
  `docs/spikes/1156/rubric.yaml`.
- THE SYSTEM SHALL record every external source in `docs/spikes/1156/sources.yaml` with
  URL, retrieval date, a pinned revision (commit SHA, release tag, arXiv version or
  document date) and a `retrieval` value of `observed`, `partial` or `not-observed`.
- THE SYSTEM SHALL record every MCTL repository read in `sources.yaml` with its commit SHA.
  For mctl-agents this means at least the SHA the report was written against.
- WHEN the traceability matrix `docs/spikes/1156/traceability.yaml` is written THE SYSTEM
  SHALL have one row per source-defined pattern or recommendation, using the paper's own
  identifiers and section references. Each row SHALL carry a definition, source section,
  layer (`native-harness`, `meta-harness` or `both`), MCTL evidence (path plus symbol),
  evidence state, gap/risk, owner and smallest action.
- THE SYSTEM SHALL cover all seven paper subsystems in the traceability matrix, each
  referenced by at least one row.
- THE SYSTEM SHALL state in the report the pattern and recommendation counts it found in
  the source. It SHALL record whether those counts were verified against the full text or
  only partially retrieved.
- THE SYSTEM SHALL classify every MCTL capability claim with exactly one evidence state:
  `implemented`, `deployed`, `configured`, `proposed` or `unknown`.
- IF a source, repository, deployment or document could not be read THEN THE SYSTEM SHALL
  mark the dependent rows `unknown` / `not-observed`. It SHALL NOT use those rows to
  justify `ADOPT_COMPONENTS` or `NATIVE_ADAPTER`.
- THE SYSTEM SHALL keep prevalence (how many harnesses use a pattern) separate from
  efficacy (evidence that the pattern improves outcomes) in separate fields. It SHALL NOT
  recommend adoption on prevalence alone.
- WHEN the Omnigent anatomy `docs/spikes/1156/omnigent-anatomy.yaml` is written THE SYSTEM
  SHALL cite a pinned commit and file path for each component claim, covering:
  session/server/runner/host, harness adapter and ACP contract, YAML configuration, event
  streaming, lifecycle (resume/fork/cancel), tool and skill portability, OS sandbox and
  egress/credential proxy, policy and approvals, budgets and telemetry, deployment/auth and
  subscription support. It SHALL also distinguish OSS behaviour from managed Databricks
  functionality.
- WHEN the comparison `docs/spikes/1156/comparison.yaml` is written THE SYSTEM SHALL
  compare DevLoop, local slots, the Claude Projects Lab, Omnigent and Symphony on execution
  responsibility, isolation, API capabilities, durability, auth, ownership, evidence,
  cost/ops and vendor lock-in. It SHALL compare ACP, native CLI/app-server and existing
  adapters on capability negotiation, version drift and semantic gaps.
- WHEN a component is listed as reusable THE SYSTEM SHALL name the MCTL primitive it would
  sit behind and the primitives it would duplicate, and SHALL reject it if it duplicates
  registry, grants, worker, routing, lifecycle or evidence.
- WHEN the conformance design `docs/spikes/1156/conformance-cases.yaml` is written THE
  SYSTEM SHALL define cases for start, stream, interrupt, cancel, resume, restart,
  lineage/worktree isolation, tool authorization, skill versions, timeout and unknown
  delivery, duplicate dispatch, budget exhaustion, policy denial, handoff and
  verify-on-stop. It SHALL also define these synthetic negatives: stale grant, forged
  grant, unauthorized repo, credential leakage, prompt injection, cross-task context
  contamination, fail-closed on missing evidence and publication bypass.
- THE SYSTEM SHALL mark every conformance case `status: planned`. Under this GO no case
  SHALL be marked `measured`.
- THE SYSTEM SHALL state in the rubric that independent approval, merge and release gates
  (ADR 016, ADR 021, ADR 025) are mandatory for every option and cannot be traded off.
- WHEN the rubric is written THE SYSTEM SHALL define the options baseline, native adapter,
  component reuse and full upstream (comparison only). It SHALL define the metrics
  lifecycle reliability, policy/evidence coverage, isolation, portability, operator
  interventions, integration/maintenance cost and resource/model cost, plus explicit kill
  criteria and prerequisites.
- WHEN the roadmap delta is written THE SYSTEM SHALL reference only issues whose number,
  title and owner were verified by a read. Unverified references SHALL be marked
  `unverified`. Any proposed new focused issue SHALL carry an explicit justification of why
  no existing issue covers it, and the spike SHALL NOT create it.
- WHILE the spike is in progress THE SYSTEM SHALL NOT change runtime code, configuration,
  gitops, grants or credentials, and SHALL NOT install or execute Omnigent, Symphony or any
  ACP agent.
- IF any artifact would contain a hostname, IP, token, secret-shaped value or internal
  infrastructure detail beyond public repository paths and image tags THEN THE SYSTEM SHALL
  fail the guard test `tests/test_spike_1156_report.py`.
- WHEN the guard test runs THE SYSTEM SHALL validate the STATUS token, row shapes, allowed
  vocabularies, seven-subsystem coverage, conformance case coverage, `planned`-only
  statuses and source pinning, offline and without network access.

## Out of scope

- Any runtime implementation: no ACP client, Omnigent adapter, Symphony runner or change to
  `orchestrator/options.py`, `orchestrator/temporal/` or the worker images.
- Live provider experiments, paid benchmarks, external software installation, and
  execution of conformance cases.
- Changes to grants, credentials, ExecutionProfiles, mctl-gitops or deployed services.
- Creating, reopening or editing issues (including #184). Auto-approval, merge, release or
  deployment.
- Engineering Lab work (POC-001..005). It is cited as owner-reported evidence only and is
  not disrupted, re-run or scope-expanded. Auto Mode is not bypassed.
- Feature-parity adoption of frameworks or vector RAG.

## Open questions

- The GO says "no implementer". This proposal assumes the deliverable docs and guard test
  land as a docs-only spike PR only after a separate explicit human approval of this
  proposal, as for #875 and #746. If the owner wants the triplet itself to be the only
  artifact, tasks 2-9 are not executed and the report content is reviewed in-proposal.
- Parent and related issue numbers (#437, #184, #18, #181, #414, #417, #418, #151, #986,
  #905 in mctlhq/.github; mctl-agents#1128, #1002) and their owners were not read in this
  Investigator run. They are recorded as `unverified` until task 7 reads them.
- The paper's exact pattern and recommendation counts and the names of the seven
  subsystems were not retrieved here: the abstract lists neither. Only "eleven production
  harnesses plus Omnigent as a contrast point" was observed.
- Omnigent has no published GitHub release at the time of reading (nightly
  `vX.Y.Z.devYYYYMMDD` tags only). The pin will be a commit SHA, and maturity must be
  judged accordingly.
- Engineering Lab, local slot tooling and mctl-claude-remote internals may be private or
  only owner-reported. They stay `unknown` / `reported` unless readable.
