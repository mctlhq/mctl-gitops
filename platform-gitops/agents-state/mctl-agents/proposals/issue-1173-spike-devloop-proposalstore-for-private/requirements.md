# Spike: ProposalStore for private proposals and leak-channel audit of private DevLoop artifacts

## Context

Spike mctlhq/mctl-agents#1169 (F0, deliverable mctlhq/mctl-agents#1171) chose the decision
`SOURCE_BINDING_FIRST`: a GitHub issue can later be bound to a private source repository on the
platform Forgejo (`git.mctl.ai`), and DevLoop would read that private source. F0 recorded two
blockers it did not resolve: "Private proposal storage: proposals for a bound source must not land
in public gitops", and the provider data question (owner decision D1 of mctlhq/mctl-agents#1174; mctlhq/.github#426 W4 is a candidate mechanism). Today every proposal is
written to the public GitOps repository under
`platform-gitops/agents-state/<service>/proposals/<slug>/`. The digest the approval grant binds to
is read from GitHub by `orchestrator/temporal/activities/proposals.py:read_proposal_content_digest`.
The `.status.yaml` flip is a gitops commit made by the `mctl-agents-approve` CWFT. So the first
private-source investigation would publish content derived from private source.

This issue (mctlhq/mctl-agents#1173, decision D4 of the F1 prerequisites issue
mctlhq/mctl-agents#1174) authorizes **research and planning only**. It asks for:
- a ProposalStore design that keeps private proposals off public surfaces without breaking the
  digest-bound approval contract;
- an inventory of every channel through which DevLoop artifacts could carry private-derived
  content;
- fail-closed semantics, identity and authority, provider data handling, and a phased estimate.

The deliverable is one document committed to the mctl-agents repository through a pull request
(see the acceptance criteria). It is not a comment on the issue and not a change to any other
repository. Because that repository and the issue are public, the text itself must be sanitized
(no addresses, no host names other than `git.mctl.ai`, no private repository, tenant, principal or
secret names); "public surfaces" here is a sanitization requirement, not a place to post to.

## User stories

- AS the platform owner I WANT one recommended ProposalStore option, compared against the existing
  approval contract, SO THAT I can make a separate, informed GO decision for the first
  implementation slice.
- AS a security reviewer I WANT a leak-channel matrix with a status and an evidence source per row
  SO THAT I can see which channels are proven safe, which are only intended to be safe, and which
  were never observed.
- AS a future implementer I WANT acceptance oracles and a fail-closed rule that a test can check
  SO THAT a private-source run can never fall back to the public store.
- AS an operator of GitHub-sourced DevLoops I WANT unbound issues to behave byte-identically SO
  THAT this work adds no risk to the existing pipeline.

## Acceptance criteria (EARS)

Deliverable shape:
- WHEN the spike's implementation task runs, THE SYSTEM SHALL produce exactly one document,
  `docs/spikes/1173-private-proposal-store.md`, plus any evidence files under `docs/spikes/1173/`.
  It adds no code, test, module, workflow, manifest, Forgejo configuration, credential,
  repository or migration.
- THE SYSTEM SHALL pin every source it cites by repository and full commit SHA, and SHALL cite
  file paths and line numbers at those SHAs.
- THE SYSTEM SHALL contain exactly one decision field, `proposal_store_decision`, whose value is
  one of `FORGEJO_PRIVATE_REPO`, `MCTL_API_STORE` or `HYBRID_OPAQUE_REFERENCE`.

Leak-channel matrix:
- THE SYSTEM SHALL give one row per channel in the matrix. Each row records:
  - writer, reader, storage class, visibility (public / org / private) and retention;
  - redaction today, and whether private-derived content can reach the channel;
  - exactly one status (IMPLEMENTED / CONFIGURED / LIVE_PASS / LIVE_FAIL / NOT_RUN) and an
    evidence source.
- THE SYSTEM SHALL cover at least these channels: issue comments and bodies; proposal files and
  `.status.yaml`; `human-input/request.json`; investigator and implementer reports and handoff
  artifacts; PR titles, bodies, comments and diffs; commit messages; branch names; review bot
  comments; Argo workflow parameters, logs and archives; worker logs and log aggregation; traces;
  usage records; notification messages; Temporal history; work items, intents, executions and
  snapshots; evidence envelopes; review receipts and spike reports; grants and decision contexts;
  caches and temporary volumes; model provider requests and responses; and operator handoff files
  between lead, Codex and slots.
- IF a channel could not be observed THEN THE SYSTEM SHALL mark it NOT_RUN and SHALL NOT describe
  it as absent, safe or unused.
- THE SYSTEM SHALL keep desired state (code, configuration) and observed state (a live read) apart
  in every row. No row is LIVE_PASS or LIVE_FAIL unless a live observation is cited, and this
  issue forbids live probes.

ProposalStore comparison:
- THE SYSTEM SHALL compare at least options (a) a private Forgejo repository, (b) an mctl-api
  content store and (c) a hybrid with an opaque public reference. The comparison criteria are:
  - digest-bound approval and the decide page;
  - supersede-on-rewrite and the freshness tick (`check_grant_freshness`);
  - the implementer and shepherd reads, and the reconcile sweep (`gitops_state.py`);
  - the `.status.yaml` flip and who writes it;
  - recovery after failure, rollback, and leak surface.
- WHILE an issue has no source binding, THE SYSTEM SHALL require the design to keep every
  existing behaviour byte-identical. That covers proposal path, slug, digest function, workflow
  id, comment text, PR body and the flip CWFT.

Fail-closed:
- IF a run is bound to private source AND its private store is unreadable, unwritable or its
  configuration is missing THEN THE SYSTEM SHALL require the design to park the loop `unknown`
  and SHALL forbid any write to the public store.
- THE SYSTEM SHALL specify a test that fails when the write path of a bound run resolves to the
  public GitOps repository.
- IF a bound run's binding is later revoked, removed or unreadable THEN THE SYSTEM SHALL require
  the design to treat the run as bound (park `unknown`). It never derives the public default
  (consistent with F0 oracle 25).

Identity, providers, estimate:
- THE SYSTEM SHALL name, for each store option, the writer and reader identities, their
  credential class and scope. It SHALL relate them to scoped tokens (mctlhq/mctl-api#218) and to
  the deploy-key bypass work (mctlhq/mctl-gitops#2543), without naming secrets.
- THE SYSTEM SHALL list each path by which private-derived content reaches an AI provider: the
  provider, the path and the control that exists today. It SHALL relate them to
  mctlhq/mctl-gitops#2159, mctlhq/.github#426 W4 and mctlhq/.github#414.
- THE SYSTEM SHALL give a phased estimate, a dependency map, ownership per repository, rollback
  per slice and the smallest next slice. It SHALL label every number as measured or estimated.

Sanitization:
- THE SYSTEM SHALL NOT write any of the following into any output of this issue:
  - addresses, or host names other than `git.mctl.ai`;
  - tailnet names, private repository names, tenant names or principal ids;
  - secret names or values, or log excerpts containing such data.
- IF the audit needs such a detail THEN THE SYSTEM SHALL record it as the opaque label
  "needs private appendix" with the class of data only.

## Out of scope

- Implementing any store, binding, policy, redaction, network or credential change.
- Any live probe of Forgejo, the cluster, Temporal, Argo, Loki, the tracing backend or a model
  provider. Any use of real private source.
- Creating the private store repository or a Forgejo bot account.
- Changing existing active proposals, `.status.yaml` files or approved digests.
- An `agents:intake` label, or any agent run beyond this investigation.
- Deciding the provider data policy (D1 of mctlhq/mctl-agents#1174; mctlhq/.github#426 W4 is a candidate mechanism). This spike only states what it gates.

## Open questions

- Is the GitHub issue that carries a binding itself public? F0 keeps issues on GitHub, and the
  slug (`issue-<N>-<kebab-title>`, `run_issue_investigator.build_slug`) derives from the issue
  title. It therefore appears in branch names, PR titles and the proposal path. This proposal
  treats the title as already public and author-controlled. It does not count the title as
  private-derived, but it flags the title as a channel the issue author controls.
- Does the decide page (mctl-api) need to render proposal content, or only the digest and a link
  for the owner? Rendering private content in mctl-api widens option (a) toward (b). This
  proposal assumes link plus digest. The page shows the owner a link to the private store, where
  the owner signs in to Forgejo.
- Which identity writes the private store: a Forgejo bot account reached from the approve CWFT, or
  a credential held by mctl-api? Its scope interacts with mctlhq/mctl-api#218 and
  mctlhq/mctl-gitops#2543, neither of which was read in this run. Their current state is
  NOT_RUN here.
- Retention of the Argo workflow log archive, Temporal history and the tracing backend was not
  read. Each is recorded as NOT_RUN, needs a private appendix where it names a store, and must be
  read in task 3.
- Operator handoff files between lead, Codex and slots are not in this repository. Their
  location and retention are unknown, and they need an owner statement (NOT_RUN).
- Forgejo is a single replica (F0, CONFIGURED). With option (a), Forgejo becomes a hard
  dependency of the approval park for bound runs. This proposal accepts that, because a bound run
  already depends on Forgejo to read source, and an outage parks `unknown`.
