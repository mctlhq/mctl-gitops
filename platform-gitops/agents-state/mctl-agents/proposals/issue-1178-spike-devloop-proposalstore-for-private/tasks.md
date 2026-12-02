# Tasks: issue-1178-spike-devloop-proposalstore-for-private

## What this proposal changes

This proposal authorizes exactly one change to **this repository (mctlhq/mctl-agents)**: add the new
Markdown file `docs/spikes/1173-private-proposal-store.md` (and, optionally, evidence files under
`docs/spikes/1173/`), commit it on the implementer branch, and let the pipeline open the docs-only pull
request. That file *is* the deliverable; the change is a repository change, the same kind of change as
`docs/spikes/1169-forgejo-source-provider.md`. The owner GO for it is decision D4 of
mctlhq/mctl-agents#1174 together with the approval of this proposal; no further gate is pending for
this file.

Nothing is posted as an issue comment. No other file and no other repository is changed: no code,
tests, modules, workflows, manifests, Forgejo configuration, credentials, repositories or migrations.
Reading other repositories (read-only, local clone or contents API) is part of writing the file. If a
step would need any other change, skip that step, write a "Blocked" note for it inside the report file,
and continue with the remaining steps.

- [ ] 1. Pin sources. Record the full commit SHAs of mctl-agents `main`, mctl-gitops `main`, mctl-api
  `main` and mctlhq/.github `main` at the start, and how each was read. Re-verify every `file:line` from
  design.md at the new mctl-agents pin. — DoD: section "Method and pins" of the report lists four SHAs;
  every citation in the report is at those SHAs, or marked NOT_RUN where the source could not be read.
- [ ] 2. Leak-channel matrix (depends on 1). Start from the 28-row draft in design.md section 1 and
  extend it by grepping the pinned mctl-agents tree for writers (`"gh",`, `post_issue_comment`,
  `print(`, `ApplicationError(`, `update_status_file`, `policy_checkpoint`, `set_attributes`), reading
  the mctl-api decide page, grant, work-item, snapshot and evidence handlers, and reading
  `argo-workflows/cluster-templates/cwft-mctl-agents-{investigate,implement,approve,shepherd,reconcile}.yaml`
  in mctl-gitops. — DoD: the matrix is in the report; every row has writer, reader, storage class,
  visibility, retention, redaction today, P?, exactly one status and an evidence citation; each grep
  command is recorded with its match count; no row is LIVE_*; every unobserved row is NOT_RUN with a
  reason.
- [ ] 3. Retention and visibility facts (depends on 2). From gitops desired state, read the Argo log
  archive and artifact repository, Temporal persistence and UI access, log aggregation, the tracing
  backend and the Forgejo backup schedule. — DoD: each retention cell is CONFIGURED with a path, or
  NOT_RUN; concrete endpoints, buckets and namespaces appear only as "needs private appendix".
- [ ] 4. ProposalStore comparison and decision (depends on 2, 3). Finalize the three-option table of
  design.md section 2 against `proposal_state.content_digest_of`, `proposals.read_proposal_content_digest`,
  the decide page, `delegated_approval.check_grant_freshness` with `dev_loop.py` `GRANT_FRESHNESS_PATCH`
  and `SUPERSEDE_REASON`, the reads in `run_implementer.py`, `run_shepherd.py` and
  `activities/gitops_state.py`, the approve CWFT flip, recovery, rollback and leak surface. Write
  exactly one row `proposal_store_decision` with one of `FORGEJO_PRIVATE_REPO`, `MCTL_API_STORE`,
  `HYBRID_OPAQUE_REFERENCE`. The design's `FORGEJO_PRIVATE_REPO` is a hypothesis: reject it if the
  evidence ranks another option higher, and restate the option-dependent oracles (O1, O2, O6) for the
  chosen option. — DoD: one decision field, the deciding facts and the chosen option's residual risks
  are in the report.
- [ ] 5. Fail-closed, identity, provider and threat sections (depends on 4). Write as text: the
  enforcement rule (store chosen only from the binding, typed `StoreUnknown`, public-remote guard) and
  test specifications T-fc-1..3; the identity and authority table related to mctlhq/mctl-api#218 and
  mctlhq/mctl-gitops#2543 (state read on GitHub read-only, or NOT_RUN); the provider-path table related
  to mctlhq/mctl-gitops#2159, mctlhq/.github#426 W4 and mctlhq/.github#414; the threat model and
  oracles O1-O11. — DoD: each section present; each oracle names the matrix rows it covers; no oracle
  is marked as executed.
- [ ] 6. Estimate, decomposition, blockers and sanitization pass (depends on 5). Write the slice table
  S0-S6 with estimates, dependency map, ownership per repository, rollback per slice and the smallest
  next slice; label every number "estimated" or "measured"; list blockers and unknowns. Then review the
  whole file for: IP address patterns, host names other than `git.mctl.ai` and `github.com`, tenant,
  tailnet, principal or private repository names, secret names or values, log excerpts. Record the
  patterns grepped and the zero-hit result in a "Sanitization check" section. — DoD: slice table,
  blockers and sanitization statement are in the report; sanitization hits are zero.
- [ ] 7. Commit and stop (depends on 6). Commit only `docs/spikes/1173-private-proposal-store.md` (and
  optional `docs/spikes/1173/*`) on the implementer branch with a `docs(spikes): ...` subject and the
  line `Refs mctlhq/mctl-agents#1173` in the commit body (no `Closes`/`Fixes`/`Resolves`). The pipeline
  pushes the branch and opens the pull request; its body is generated by the orchestrator and, for this
  spike-titled issue, uses `Refs` for #1178. Do not post an issue comment, do not edit the file after
  the commit, do not wait for review. — DoD: `git diff --name-only origin/main...HEAD` lists only the
  report file (and optional evidence files); the commit message contains `Refs mctlhq/mctl-agents#1173`.

## Tests

The change is a Markdown file; it adds no executable tests. Its checks are documentary and are run by
the implementer before committing (T2-T5, T7) or by the reviewer after the PR opens (T1, T6):

- [ ] T1. Citation check: a reviewer resolves at least 10 `file:line` citations at the pinned SHAs and
  records the result in the PR review.
- [ ] T2. Matrix completeness: every channel class in requirements.md has at least one row; every row
  has exactly one status and a non-empty evidence cell.
- [ ] T3. `grep -cE 'LIVE_(PASS|FAIL)'` over the matrix rows returns 0 (live probes are out of scope;
  the status legend itself is excluded).
- [ ] T4. Exactly one `proposal_store_decision` field exists and its value is one of the three names.
- [ ] T5. Sanitization grep (IPv4/IPv6 patterns, host-name patterns other than `git.mctl.ai` and
  `github.com`) over the report returns no hits.
- [ ] T6. A reviewer confirms that T-fc-1..3 and O1-O11 can be written in the next slice without a new
  design decision.
- [ ] T7. `git diff --name-only origin/main...HEAD` shows only `docs/spikes/1173-private-proposal-store.md`
  and optional `docs/spikes/1173/` files.

## Rollback

Revert the docs pull request. No runtime, configuration, credential or data state is touched; existing
proposals (including the closed #1173 directory) and approved digests are not modified.
