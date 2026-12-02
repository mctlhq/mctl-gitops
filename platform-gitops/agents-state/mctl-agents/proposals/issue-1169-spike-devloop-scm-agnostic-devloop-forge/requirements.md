# Spike: SCM-agnostic DevLoop with Forgejo (git.mctl.ai) as private source provider

## Context

Issue mctlhq/mctl-agents#1169 (owner GO 2026-12-01, planning only) asks whether the existing
Temporal/Argo DevLoop (issue -> investigator -> proposal -> approval -> implementer -> PR ->
shepherd -> gated merge) can use the platform's self-hosted Forgejo at git.mctl.ai as a
**private source provider**. The first candidate consumer is the private MCP Platform core
(mctlhq/.github#451). The spike must not create a second orchestrator, review authority or
GitHub migration. It must produce an inventory of GitHub seams, a capability matrix, a threat
model, phase estimates, a candidate provider interface, exact acceptance oracles and one
outcome: SOURCE_BINDING_FIRST, FULL_FORGEJO_PROVIDER or DEFER_PRIVATE_GITHUB.

This matters because DevLoop identity, workflow IDs, checkout, PR creation, CI reads, review
gating and merge are all hard-wired to `https://github.com/mctlhq/...` today (for example
`orchestrator/temporal/issue_ref.py:12`, `orchestrator/run_implementer.py:1839`,
`orchestrator/run_shepherd.py:1603-2005`). Private code that must not live on GitHub cannot
enter the loop without an explicit, provider-aware identity. If that identity is wrong, it can
cause workflow-ID collisions, dedup failures or merges that bypass review. **This proposal
recommends SOURCE_BINDING_FIRST**: GitHub keeps the issue and roadmap role, and an explicit,
immutable Forgejo source binding is added for the read-only investigator path first (slice F1).
Branch/PR, CI, review and merge on Forgejo (F2-F4) stay behind separate owner GOs and are
designed here only to the depth needed to estimate them.

## User stories

- AS the platform owner I WANT a source-pinned inventory of every GitHub-specific seam in the
  DevLoop SO THAT I can decide what a Forgejo source provider would really cost.
- AS the platform owner I WANT a capability matrix (IMPLEMENTED / CONFIGURED / LIVE_PASS /
  LIVE_FAIL / NOT_RUN) for Forgejo SO THAT I do not mistake desired state for proven behaviour.
- AS the investigator operator I WANT a GitHub issue to name a private Forgejo repository
  through an explicit, verified binding SO THAT the investigator can read private source without
  mirroring it to GitHub.
- AS a reviewer I WANT existing GitHub workflow IDs, work items, receipts and gates to stay
  byte-for-byte unchanged SO THAT the new provider cannot regress or collide with the existing
  loop.
- AS the security owner I WANT every Forgejo capability gap to fail closed SO THAT no merge,
  push or review is ever allowed on unreadable or unproven state.

## Acceptance criteria (EARS)

Spike deliverables (this proposal's tasks):

- WHEN the spike completes THE SYSTEM SHALL contain `docs/spikes/1169-forgejo-source-provider.md`
  with a seam inventory that names file:line at a pinned SHA for every GitHub-specific call site
  in mctl-agents and lists the mctl-api, .github and mctl-gitops seams. Each mctl-agents seam
  shall be classified as `pure-git` or `host-api` and tagged with a slice F0-F4.
- WHEN the spike completes THE SYSTEM SHALL contain a capability matrix in which every Forgejo
  capability has exactly one status from {IMPLEMENTED, CONFIGURED, LIVE_PASS, LIVE_FAIL,
  NOT_RUN} and the evidence source for it. A capability not exercised live is never LIVE_PASS.
- WHEN the spike completes THE SYSTEM SHALL record exactly one outcome token from
  {SOURCE_BINDING_FIRST, FULL_FORGEJO_PROVIDER, DEFER_PRIVATE_GITHUB}, with blockers, unknowns,
  the repo and CI choice, and the next smallest slice.
- WHEN the spike completes THE SYSTEM SHALL contain a threat model that covers at least
  provider confusion, URL/host override, workflow-ID collision, stale or forged receipts,
  reviewer/author overlap, forged CI status, untrusted PR code reaching secrets, private source
  leaving the trust boundary, and an unavailable provider.
- WHEN the spike completes THE SYSTEM SHALL contain a candidate `SourceProvider` /
  `ScmProvider` interface definition (types only, not wired) and the test oracles listed in
  design.md "Acceptance oracles".

Constraints for the future slices that the design defines (binding on F1+ implementations):

- WHILE an issue URL matches the existing `https://github.com/mctlhq/<repo>/issues/<n>` shape and
  has no source binding THE SYSTEM SHALL derive exactly the same workflow ID
  (`dev-loop-mctlhq-<repo>-<n>`), engine refs and target repo as today.
- IF a source binding names a host that is not in the closed provider registry, or a repository
  whose stable numeric ID does not match the bound ID THEN THE SYSTEM SHALL refuse the run
  before any clone or model call.
- IF the source provider is unreachable, returns a non-2xx response or a partial listing THEN THE
  SYSTEM SHALL fail the step as `unknown`. It shall never treat the result as "absent", "empty"
  or "passed".
- WHILE a Forgejo-bound DevLoop runs THE SYSTEM SHALL keep private source, diffs, prompts and
  logs inside the approved boundary. It shall publish only sanitized summaries or opaque
  references to public GitHub issues or public gitops.
- IF a merge on a Forgejo PR is requested THEN THE SYSTEM SHALL require all of the following,
  and refuse the merge with a fail-closed code if any is unmet or unreadable: the exact
  repository plus head and base SHAs, an independent reviewer distinct from the author, required
  checks from a trusted producer on the exact head, a fresh merge-time revalidation, and a human
  approval grant.
- IF any slice F1-F4 would mutate Forgejo configuration, create credentials, enable Actions or a
  runner, or deploy THEN THE SYSTEM SHALL NOT proceed without a separate explicit owner GO for
  that slice.

## Out of scope

- Any implementation, Forgejo config change, credential creation, runner or Actions enablement,
  new repository, agent run, deployment, migration or release (per the issue).
- Migrating any existing mctlhq GitHub repository to Forgejo, or mirroring private source to
  GitHub.
- Changing `run_shepherd.GATING_BOTS`, existing active proposals, ADR 025 receipt semantics for
  GitHub, or D6.
- Building a second orchestrator, review authority or agent platform.
- Research for mctlhq/.github#450 or blocking #451 MP0/MP1.

## Open questions

- Is the investigator's private source path allowed to send private Forgejo code to the current
  model provider? This is #426 governance. The spike assumes NO until an owner decision records
  otherwise, so F1 is gated on it.
- Which mctl-api surface owns the source-binding record: a new table, gitops, or a field on the
  WorkItem? The design proposes an mctl-api-owned binding referenced by an opaque id and leaves
  the final owner to mctl-api review.
- Agent pods cannot reach the Forgejo Service in-cluster today: `allow-forgejo-http` admits only
  traefik, monitoring, reconcile and restore-drill. Should F1 use the public host through
  Cloudflare or a new NetworkPolicy? The design prefers a scoped NetworkPolicy, which needs a
  separate gitops GO.
- The installed Forgejo version is 15.0.9 (chart 17.1.7) per gitops. The branch protection,
  commit status and merge API semantics (required approvals, dismiss stale approvals, status
  check contexts, `head_commit_id` on merge) have not been verified live.
- Whether source-only support (F1) is independently useful for #451 depends on whether #451
  needs PRs on Forgejo or only investigation. This is left for the owner decision.
