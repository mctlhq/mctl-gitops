# Tasks: issue-1169-spike-devloop-scm-agnostic-devloop-forge

Scope of these tasks: slice F0 only, and it is **documentation only**. The single file written is
`docs/spikes/1169-forgejo-source-provider.md` in mctlhq/mctl-agents. No Python module, no test
file, no workflow, no mctl-gitops, mctl-api or .github change, no Forgejo configuration,
credential, runner or deployment. Issue #1169 authorizes planning only. This proposal stays
`proposed` until the owner approves it. That approval is the explicit GO for exactly one
docs-only implementer run (the single file above, opening one PR) and for nothing else: no other
agent run, no F1-F4, no fixture. F1-F4 each need a separate owner GO and a separate proposal.

Hard rule for the implementer: if a task seems to need anything other than editing that one
markdown file, stop and report it. Do not create code to satisfy a task.

- [ ] 1. Write the seam inventory for mctl-agents at a pinned SHA (record the SHA you read, from
  current main). Cover every `gh`, `api.github.com`, GraphQL and `mctlhq/{...}` call site in
  `orchestrator/` (start from `grep -rnE '"gh",|api\.github\.com|graphql|f"mctlhq/' orchestrator`),
  plus `issue_ref.py`, `review_receipts.py` and `policy_checkpoint.py`. Include work items,
  events, receipts, release and recovery consumers, not only call sites.
  — DoD: every site has file:line, `pure-git`/`host-api`, a category (identity, checkout/auth,
  comment, branch, PR, checks, review, poll, merge, provenance, lifecycle) and a target slice
  F0-F4. The grep match count and the row count are both stated; a mismatch is explained. A
  matching count is not claimed as proof of completeness.
- [ ] 2. (depends on 1) Extend the inventory to mctl-api (`internal/temporalclient/client.go`,
  `internal/api/handlers_dev_loop.go`, `internal/reviewreceipts`), mctlhq/.github
  (`review-gate-controller.yml`) and mctl-gitops (the forgejo files named in design.md), each at
  the current main SHA of that repo. Verify the current state of mctl-agents#986/#905/#907/#906
  and .github#281 (read-only, via `gh api`).
  — DoD: each external seam is cited as repo@SHA:path:line. Any repo or item that cannot be read
  is recorded as NOT_RUN with the reason, never omitted and never assumed absent.
- [ ] 3. (depends on 2) Complete the capability matrix using exactly one of the five statuses
  IMPLEMENTED / CONFIGURED / LIVE_PASS / LIVE_FAIL / NOT_RUN per row. Put desired-state notes,
  historical observations and source limits in separate columns, never inside the status cell.
  Add Forgejo 15.0.9 documentation references for branch protection, required status contexts,
  commit status and merge-with-head (cite the doc URL and version).
  — DoD: no row lacks an evidence source. No row is LIVE_PASS or LIVE_FAIL without a recorded
  live observation, and none is allowed in this slice. Desired state (manifests, runbooks) is
  CONFIGURED at most. Network reachability, runner state, registry restore and pull by digest are
  NOT_RUN.
- [ ] 4. (depends on 1) Write the threat model table: threat, affected seam, control, slice and
  residual risk. Cover every threat in requirements.md.
  — DoD: every requirement threat has a row and a named oracle from design.md.
- [ ] 5. (depends on 1) Describe the candidate provider interface and the identity model as
  text and illustrative signatures inside the spike doc, including the sealed `source_sha`, the
  closed host registry and the undefined Forgejo issue/PR identity for option B. Record, as a
  table of pinned values read from the current code and not as test code, the GitHub workflow IDs
  and engine refs that must stay byte-identical (golden vectors for oracle 1).
  — DoD: no module or test file is created. The doc states which F1 change would have to keep
  each pinned value unchanged.
- [ ] 6. (depends on 5) Record the phase estimates, dependency map, repository ownership
  (mctl-agents: provider adapters; mctl-api: binding store and ingress; mctl-gitops:
  NetworkPolicy, bot teams, CI templates; .github: review controller), migration and rollback
  per slice, and the synthetic E2E fixture spec. The fixture is one private synthetic Forgejo
  repo with no real product code and a single-repo bot team.
  — DoD: each slice lists its own GO prerequisite and rollback. The acceptance oracles list
  includes the merge NO-GO cases from design.md (base moved, missing required check,
  unauthenticated receipt, bypass, unknown merge outcome, digest-bound owner decision with MFA
  as a separate gate).
- [ ] 7. (depends on 3, 4, 6) Write the decision section with one decision field carrying the
  outcome token `SOURCE_BINDING_FIRST` (the alternatives may be named elsewhere in the doc),
  blockers and unknowns (#426 model-data decision, agent-to-Forgejo network path, branch
  protection and merge semantics, binding store owner, private proposal storage, usefulness of
  F1 for #451), the repo choice (synthetic private repo on git.mctl.ai), the CI choice (Argo +
  Forgejo commit status, polling) and the next smallest slice (F1 investigator read-only).
  — DoD: exactly one decision field, its token matches requirements.md and design.md, and the
  doc states that F1 is not authorized by this slice.
- [ ] 8. (depends on 7) Open a docs-only PR in mctlhq/mctl-agents containing only
  `docs/spikes/1169-forgejo-source-provider.md`, and request an independent review (#281
  process). After that PR is open and reviewed, the implementer stops; the spike outcome goes to
  the owner for a separate decision.
  — DoD: `git diff --name-only origin/main...HEAD` lists exactly that one path. No F1+ work
  starts without a recorded owner GO.

## Checks (manual, no new test code)

- [ ] C1. The PR diff touches exactly one file, the spike doc.
- [ ] C2. The doc contains exactly one decision field with one outcome token and the matrix
  uses only the five allowed statuses (checked by reading, or by a command run locally and not
  committed).
- [ ] C3. Existing CI is unchanged and green; no workflow, test or source file is in the diff.

## Rollback

F0 adds only `docs/spikes/1169-forgejo-source-provider.md`. Rollback is reverting that single PR.
No runtime behaviour, workflow IDs, gitops, Forgejo configuration or credentials change, so
nothing else needs undoing. Later slices record their own rollback in task 6.
