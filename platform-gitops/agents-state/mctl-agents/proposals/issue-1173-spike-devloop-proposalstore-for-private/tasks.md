# Tasks: issue-1173-spike-devloop-proposalstore-for-private

Planning only. Every task produces documents or research results. No code, tests, modules,
workflows, manifests, Forgejo configuration, credentials, repositories, agent runs or migrations.
If a task seems to need any of these, do not do it: stop, and record the blocker as a short
"Blocked" note in the body of the pull request of task 7 (if no pull request can be opened, as a
one-line status on the issue that carries no research content).

The deliverable is a file committed to the mctl-agents repository: the implementer creates the
branch, commits `docs/spikes/1173-private-proposal-store.md` (and optional files under
`docs/spikes/1173/`) and opens the docs-only pull request of task 7. That is the change this
proposal authorizes. The research is not posted as an issue comment, and no other repository
changes. Source reads are read-only and are part of producing that file.

- [ ] 1. Pin sources. Record the full commit SHAs of mctl-agents `main`, mctl-gitops `main`,
  mctl-api `main` and mctlhq/.github `main` at the start of the work. These are read-only reads
  (local clone, or the contents API). Re-verify every line number cited in `design.md` at the new
  mctl-agents pin. — DoD: a "Method and pins" section in
  `docs/spikes/1173-private-proposal-store.md` lists the four SHAs and how each was read, and
  every citation in the report is at those SHAs.
- [ ] 2. Complete the leak-channel inventory (depends on 1). Start from the 27-row draft matrix in
  `design.md`, then extend it:
  - Grep the pinned mctl-agents tree for writers: `"gh",`, `post_issue_comment`, `print(`,
    `ApplicationError(`, `update_status_file`, `policy_checkpoint.checkpoint`, `set_attributes`.
  - Read the mctl-api decide page, grant, work-item, snapshot and evidence handlers at the pin,
    read-only.
  - Read the investigate, implement and approve CWFT definitions in mctl-gitops.

  Each row gets writer, reader, storage class, visibility, retention, redaction today, P?, exactly
  one status (IMPLEMENTED / CONFIGURED / LIVE_PASS / LIVE_FAIL / NOT_RUN) and an evidence
  citation. — DoD: the matrix is in the report. The command used for each grep is recorded with
  its match count. No row is LIVE_* (no live probe is authorized). Every unobserved row is
  NOT_RUN with a reason.
- [ ] 3. Retention and visibility facts (depends on 2). Read from gitops desired state, for:
  - the Argo log archive and the artifact repository;
  - Temporal persistence and its UI access;
  - log aggregation and the tracing backend;
  - the Forgejo backup schedule.

  Record each as CONFIGURED with the path, or as NOT_RUN. Concrete endpoints, bucket names and
  namespaces go only into a "needs private appendix" label. — DoD: each retention cell in the
  matrix is filled or NOT_RUN, and no concrete location is published.
- [ ] 4. ProposalStore comparison and decision (depends on 2). Finalize the three-option table
  from `design.md` against:
  - digest binding (`proposal_state.content_digest_of`, `proposals.read_proposal_content_digest`);
  - the decide page;
  - supersede and freshness (`delegated_approval.check_grant_freshness`, `dev_loop.py`
    `GRANT_FRESHNESS_PATCH`);
  - the implementer, shepherd and reconcile reads (`run_implementer.py`, `run_shepherd.py`,
    `activities/gitops_state.py`);
  - the flip writer, recovery, rollback and leak surface.

  Write exactly one field, `proposal_store_decision`, whose value is one of the three option
  names, chosen from the evidence of tasks 2 and 3. `FORGEJO_PRIVATE_REPO` in `design.md` is a
  working hypothesis, not a result: reject it if the evidence ranks another option higher, and
  record the facts that decided it.
  — DoD: one decision field, the reasons, and the residual risks of the chosen option are in the
  report.
- [ ] 5. Fail-closed, identity, provider and threat sections (depends on 4).
  - Fail-closed: write the enforcement rule (store chosen only from the binding, typed
    `StoreUnknown`, public-remote guard) and the three specified tests T-fc-1..3, as text only.
  - Identity: write the identity and authority table, relating it to mctlhq/mctl-api#218 and
    mctlhq/mctl-gitops#2543. Read their state on GitHub read-only, or mark it NOT_RUN.
  - Providers: write the provider-path table, relating it to mctlhq/mctl-gitops#2159,
    mctlhq/.github#426 W4 and mctlhq/.github#414.
  - Threats: write the threat model and acceptance oracles O1-O11.

  — DoD: each section is present, each oracle names the matrix rows it covers, and no oracle is
  marked as executed.
- [ ] 6. Estimate, decomposition and sanitization pass (depends on 5).
  - Write the slice table S0-S6 with estimates, the dependency map, ownership per repository,
    rollback per slice and the smallest next slice (S1). Label every number "estimated" or
    "measured".
  - Run a sanitization review of the whole report: no addresses; no host names other than
    `git.mctl.ai`; no tailnet, private repository, tenant or principal names; no secret names or
    values; no log excerpts.
  - Record the review method in the report, for example a list of the patterns grepped for and a
    zero-hit result.

  — DoD: the slice table and the sanitization statement are in the report. The PR contains only
  `docs/spikes/1173-private-proposal-store.md` (and optional files under `docs/spikes/1173/`).
- [ ] 7. Open the docs PR with `Refs mctlhq/mctl-agents#1173` (not `Closes`), state "planning
  only" in the PR body, and stop. Independent review and the owner decision follow separately.
  The implementer does not wait for the review and does not edit the file again after the PR is
  open. — DoD: PR open, the issue is not auto-closed, and no other repository is changed.

## Tests

This slice adds no executable tests (planning only). Its checks are documentary:

- [ ] T1. Citation check: every `file:line` in the report resolves at the pinned SHA. A reviewer
  checks a sample of at least 10 citations and records the result in the pull-request review
  after it is open (not by the implementer, and not inside the report file in this run).
- [ ] T2. Matrix completeness: every channel class listed in the issue's research question 1 has
  at least one row. Every row has exactly one status and a non-empty evidence cell.
- [ ] T3. No LIVE_* status appears without a cited live observation. Because live probes are out
  of scope, the expected count is 0.
- [ ] T4. Exactly one `proposal_store_decision` field exists, and its value is one of the three
  named options.
- [ ] T5. Sanitization grep over the report returns no hits for IP address patterns, or for
  host-name patterns other than `git.mctl.ai`. The report names no tenant, repository or secret
  outside the public mctlhq repositories it cites.
- [ ] T6. The fail-closed tests T-fc-1..3 and oracles O1-O11 are specified precisely enough that
  the next slice can write them without a new design decision. The reviewer confirms this.

## Rollback

Revert the docs PR. Nothing else changes: no runtime, configuration, credential or data state is
touched by this issue, and existing proposals and approved digests are not modified.
