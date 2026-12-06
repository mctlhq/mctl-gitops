# Spike: ProposalStore for private proposals and leak-channel audit (retry of #1173)

## Context

Spike mctlhq/mctl-agents#1169 (F0, deliverable mctlhq/mctl-agents#1171) chose `SOURCE_BINDING_FIRST`:
a GitHub issue can later be bound to a private source repository on the platform Forgejo
(`git.mctl.ai`), and DevLoop would then read private source. F0 left two blockers open (section 11 of
`docs/spikes/1169-forgejo-source-provider.md`): proposals for a bound source must not land in the
public GitOps repository, and private-derived content must not reach an AI provider without a policy
decision (owner decision D1 of mctlhq/mctl-agents#1174). Today every proposal is written to and read
from public GitOps under `platform-gitops/agents-state/<service>/proposals/<slug>/`
(`orchestrator/temporal/activities/proposals.py:48-49`), and the approval digest is computed over files
read from there (`orchestrator/proposal_state.py:167,191`). The first private-source investigation
would therefore publish content derived from private source.

This issue (mctlhq/mctl-agents#1178) is a retry of mctlhq/mctl-agents#1173, under the same owner GO
(decision D4 of mctlhq/mctl-agents#1174). The #1173 proposal was approved, but the implementer refused
it with `refused-scope`: its wording made the deliverable read like a report to post on the issue, and
the implementer's `scope` refusal kind covers "the deliverable is not a change to this repository"
(`orchestrator/run_implementer.py:425-431`). This proposal states the deliverable as what it is: **a
change to this repository that adds one Markdown file**, `docs/spikes/1173-private-proposal-store.md`
(optional evidence files under `docs/spikes/1173/`), delivered as one docs-only pull request. The file
name keeps the number 1173 as the issue requires. Precedent: `docs/spikes/1169-forgejo-source-provider.md`
was delivered the same way.

## User stories

- AS the platform owner I WANT one recommended ProposalStore option, compared against the existing
  approval contract, SO THAT I can make a separate, informed GO decision for the first implementation
  slice.
- AS a security reviewer I WANT a leak-channel matrix with a status and an evidence source per row SO
  THAT I can see which channels are implemented, only configured, or never observed.
- AS a future implementer I WANT acceptance oracles and a fail-closed rule that a test can check SO
  THAT a private-source run can never fall back to the public store.
- AS an operator of GitHub-sourced DevLoops I WANT unbound issues to stay byte-identical SO THAT this
  work adds no risk to the existing pipeline.
- AS the Tier 2 implementer I WANT the deliverable named as one file to add to this repository SO THAT
  I do not mistake it for an issue comment and refuse it as out of scope.

## Acceptance criteria (EARS)

Deliverable shape:
- WHEN the implementation step runs THE SYSTEM SHALL add exactly one file to mctlhq/mctl-agents,
  `docs/spikes/1173-private-proposal-store.md`, plus optional evidence files under
  `docs/spikes/1173/`, committed on the implementer's branch so that one docs-only pull request opens.
- THE SYSTEM SHALL change no other file in any repository: no code, test, module, workflow, manifest,
  Forgejo configuration, credential, repository or migration. The only exception is the standard
  pipeline transitions of this proposal itself (the status changes of the current #1178 proposal and
  the automatic pull-request notification with its generated links), which the pipeline writes and
  which are not an agent change.
- THE SYSTEM SHALL NOT post the research as an issue comment. The research lives only in the committed
  file.
- WHEN the commit is created THE SYSTEM SHALL include the line `Refs mctlhq/mctl-agents#1173` in the
  commit message and SHALL NOT use `Closes`, `Fixes` or `Resolves` for #1173 or #1178.
- THE SYSTEM SHALL pin every source it cites by repository and full commit SHA, and SHALL cite file
  paths and line numbers at those SHAs.
- THE SYSTEM SHALL contain exactly one decision field, `proposal_store_decision`, whose value is one of
  `FORGEJO_PRIVATE_REPO`, `MCTL_API_STORE` or `HYBRID_OPAQUE_REFERENCE`, chosen from the evidence in the
  report. The working hypothesis in design.md is not a pre-written answer.

Leak-channel matrix:
- THE SYSTEM SHALL give one row per channel with: writer, reader, storage class, visibility (public /
  org / private), retention, redaction today, whether private-derived content can reach it, exactly one
  status (IMPLEMENTED / CONFIGURED / LIVE_PASS / LIVE_FAIL / NOT_RUN) and an evidence source.
- THE SYSTEM SHALL cover at least: issue comments and bodies; proposal files and `.status.yaml`;
  `human-input/request.json`; investigator and implementer reports and handoff artifacts; PR titles,
  bodies, comments and diffs; commit messages; branch names; review bot comments; Argo workflow
  parameters, logs and archives; worker logs and log aggregation; traces; usage records; notification
  messages; Temporal history; work items, intents, executions and snapshots; evidence envelopes; review
  receipts and spike reports; grants and decision contexts; caches and temporary volumes; model
  provider requests and responses; handoff files between lead, Codex and slots.
- IF a channel could not be observed THEN THE SYSTEM SHALL mark it NOT_RUN and SHALL NOT describe it as
  absent, safe or unused.
- WHILE live probes are out of scope THE SYSTEM SHALL record no LIVE_PASS or LIVE_FAIL status.

ProposalStore comparison:
- THE SYSTEM SHALL compare at least (a) a private Forgejo repository, (b) an mctl-api content store and
  (c) a hybrid with an opaque public reference and digest, against: digest-bound approval, the decide
  page, supersede-on-rewrite and the freshness tick (`check_grant_freshness`), the implementer and
  shepherd reads, the reconcile sweep, the `.status.yaml` flip and its writer, recovery, rollback and
  added leak surface.
- WHILE an issue has no source binding THE SYSTEM SHALL require every future slice to keep proposal
  path, slug, digest function, workflow id, comment text, PR title and body and the flip CWFT
  byte-identical.

Fail-closed:
- IF a run is bound to private source AND its private store is unreadable, unwritable or unconfigured
  THEN THE SYSTEM SHALL require the design to park the loop `unknown` and SHALL forbid any write to the
  public store.
- THE SYSTEM SHALL specify (as text) a test that fails when the write path of a bound run resolves to
  the public GitOps repository.
- IF a bound run's binding is revoked, removed or unreadable after start THEN THE SYSTEM SHALL require
  the run to be treated as bound and parked `unknown` (consistent with F0 oracle 25).

Identity, providers, estimate:
- THE SYSTEM SHALL name, per store option, writer and reader identities with credential class and
  scope, related to mctlhq/mctl-api#218 and mctlhq/mctl-gitops#2543, without naming secrets.
- THE SYSTEM SHALL list each path by which private-derived content reaches an AI provider, with the
  provider, the path and today's control, related to mctlhq/mctl-gitops#2159, mctlhq/.github#426 W4
  and mctlhq/.github#414.
- THE SYSTEM SHALL give a phased estimate, a dependency map, ownership per repository, rollback per
  slice and the smallest next slice, labelling every number as measured or estimated.

Sanitization (content rule, independent of where the text is delivered):
- THE SYSTEM SHALL NOT write into the report, the commit message or any other output of this issue
  (text generated by the pipeline itself, such as the pull-request link and the spec link it adds,
  is outside this rule):
  addresses; host names other than `git.mctl.ai`; tailnet names; private repository, tenant or
  principal names or ids; secret names or values; log excerpts containing such data.
- IF the audit needs such a detail THEN THE SYSTEM SHALL write the opaque label "needs private
  appendix" and describe only the class of data.

## Out of scope

- Implementing any store, binding, policy, redaction, network or credential change.
- Any live probe of Forgejo, the cluster, Temporal, Argo, log aggregation, the tracing backend or a
  model provider; any use of real private source.
- Creating a private store repository or a Forgejo bot account.
- Changing existing active proposals, `.status.yaml` files or approved digests (including the closed
  #1173 proposal directory) by hand or by the agent. The standard pipeline status transitions of the
  current #1178 proposal are not covered by this exclusion.
- The `agents:intake` label, or any agent run beyond this investigation and the implement step that
  adds the file.
- Deciding the provider data policy (D1 of mctlhq/mctl-agents#1174). The report only states what it
  gates.

## Open questions

- Is the bound GitHub issue itself public? The slug (`build_slug`, `orchestrator/run_issue_investigator.py:463`)
  derives from the issue title and appears in the proposal path, branch name and PR title. This
  proposal treats the title as public and author-controlled, and flags it as a channel.
- Does the decide page (mctl-api, not read here) render proposal content, or only digest and link?
  This proposal assumes digest and link; rendering content would move option (a) toward (b).
- Which identity writes the private store: a Forgejo bot used only by CWFT steps, or a credential held
  by mctl-api? Depends on mctlhq/mctl-api#218 and mctlhq/mctl-gitops#2543, whose state was not read
  (NOT_RUN).
- Retention of the Argo log archive, Temporal history, log aggregation and the tracing backend was not
  read beyond the CWFT `ttlStrategy` (NOT_RUN; needs private appendix where it names a store).
- Location and retention of operator handoff files between lead, Codex and slots: not in any
  repository read (NOT_RUN; needs an owner statement).
- The orchestrator writes the PR body (`_pr_title_and_body`, `orchestrator/run_implementer.py:3798`);
  for a spike-titled issue it references the source issue (#1178) with `Refs`, not `Closes`
  (`orchestrator/spike_issue.py`). The `Refs mctlhq/mctl-agents#1173` line the issue asks for is
  therefore carried in the commit message (and the report header), since the agent does not write the
  PR body.
