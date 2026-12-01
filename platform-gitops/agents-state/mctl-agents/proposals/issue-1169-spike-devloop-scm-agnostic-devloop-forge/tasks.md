# Tasks: issue-1169-spike-devloop-scm-agnostic-devloop-forge

Scope of these tasks: slice F0 only. This means docs plus unwired pure types and tests in
mctl-agents. There are no Forgejo config changes, credentials, runner, deployments or agent
runs. F1-F4 each need a separate owner GO and a separate proposal.

- [ ] 1. Write `docs/spikes/1169-forgejo-source-provider.md` with the seam inventory for
  mctl-agents at a pinned SHA. Cover every `gh`, `api.github.com`, GraphQL and `mctlhq/{...}`
  call site in `orchestrator/` (start from `grep -rnE '"gh",|api\.github\.com|graphql|f"mctlhq/'
  orchestrator`), plus `issue_ref.py`, `review_receipts.py` and `policy_checkpoint.py:66-78`.
  — DoD: every site has file:line, `pure-git`/`host-api`, the category (identity, checkout/auth,
  comment, branch, PR, checks, review, poll, merge, provenance, lifecycle) and a target slice
  F0-F4. The grep count matches the inventory row count.
- [ ] 2. (depends on 1) Extend the inventory to mctl-api (`internal/temporalclient/client.go`,
  `internal/api/handlers_dev_loop.go`, `internal/reviewreceipts`), mctlhq/.github
  (`review-gate-controller.yml`) and mctl-gitops (forgejo files listed in design.md) at their
  current main SHAs. Verify the current state of mctl-agents#986/#905/#907/#906 and .github#281.
  — DoD: each external seam is cited with repo@SHA:path:line. Any repo that cannot be read is
  recorded as NOT_RUN with the reason, never omitted.
- [ ] 3. (depends on 2) Complete the capability matrix in the spike doc using only the five
  statuses. Add the Forgejo 15.0.9 API documentation references for branch protection, required
  status contexts, commit status and merge-with-head. — DoD: no row lacks an evidence source.
  No row is LIVE_PASS without a recorded live observation.
- [ ] 4. (depends on 1) Write the threat model table: threat, affected seam, control, slice and
  residual risk. Cover at least the threats listed in requirements.md. — DoD: every requirement
  threat has a row and a named oracle from design.md.
- [ ] 5. (depends on 1) Add `orchestrator/scm/types.py` with frozen dataclasses `SourceRef`,
  `SourceBinding` (sealed with `context_snapshot.canonical_json`/`hash_bytes`, id `sb_` + 16
  hex), a closed `PROVIDER_HOSTS = {"github": "github.com", "forgejo": "git.mctl.ai"}` and the
  `SourceProvider`/`ChangeProvider`/`CheckProvider`/`MergeProvider` Protocols and
  `ProviderUnknown`. Also add `derive_default_source(issue_url)`, which returns the GitHub
  SourceRef today's code implies. — DoD: the module imports nothing from `run_*`, `temporalio`
  or network code. It is not imported by any runtime path (checked by a test).
- [ ] 6. (depends on 5) Record the phase estimates, dependency map, repository ownership
  (mctl-agents: provider adapters; mctl-api: binding store and ingress; mctl-gitops:
  NetworkPolicy, bot teams, CI templates; .github: review controller), migration and rollback
  per slice, and the synthetic E2E fixture spec. The fixture is one private synthetic Forgejo
  repo with no real product code and a single-repo bot team. — DoD: each slice lists its own
  GO prerequisite and rollback.
- [ ] 7. (depends on 3, 4, 6) Write the decision section with the outcome
  `SOURCE_BINDING_FIRST`, blockers and unknowns (#426 model-data decision, agent-to-Forgejo
  network path, branch-protection and merge semantics, binding store owner, private proposal
  storage), the repo choice (synthetic private repo on git.mctl.ai), the CI choice (Argo +
  Forgejo commit status, polling) and the next smallest slice (F1 investigator read-only).
  — DoD: exactly one outcome token appears, and it matches requirements.md and design.md.
- [ ] 8. (depends on 7) Open the docs/types PR and request an independent review (#281
  process). Stop at proposed for the owner decision. — DoD: no F1+ work starts without a
  recorded owner GO.

## Tests

- [ ] T1. `tests/test_scm_identity_vectors.py`: for a fixed set of GitHub issue URLs, assert
  that `issue_ref.workflow_id_for`, `request_engine_ref`, `run_engine_ref` and
  `derive_default_source` output equal checked-in golden vectors. This pins oracle 1 before any
  F1 change.
- [ ] T2. `SourceRef` with a host outside `PROVIDER_HOSTS`, a non-numeric `repo_id`, an owner or
  repo with `/`, `..` or URL metacharacters, or a provider/host mismatch raises `ValueError`
  (oracle 2 shape).
- [ ] T3. `SourceBinding` content hash is stable across key order. The `sb_` id is derived from
  the hash. Unknown keys are rejected.
- [ ] T4. An import-graph test asserts that `orchestrator/scm/types.py` is not imported by
  `run_issue_investigator`, `run_implementer`, `run_shepherd` or `temporal/` in F0.
- [ ] T5. Existing suites pass unchanged: `tests/test_review_receipts.py` (ADR 025 vectors) and
  the issue_ref/dev_loop tests.
- [ ] T6. A docs lint test asserts that the spike doc contains exactly one of the three outcome
  tokens and that the capability matrix uses only the five allowed statuses.

## Rollback

F0 adds only `docs/spikes/1169-forgejo-source-provider.md`, `orchestrator/scm/types.py` (unwired)
and tests. Rollback is reverting that single PR. No runtime behaviour, workflow IDs, gitops,
Forgejo configuration or credentials change, so nothing else needs undoing. For later slices,
each has its own rollback recorded in task 6. For F1, the rollback is disabling binding
acceptance in mctl-api: unbound issues are unaffected by construction (T1), and existing
bindings fail closed to `unknown`.
