# Observe-only automatic proposal review before the DevLoop decision

## Context

mctlhq/mctl-agents#891. Goal: Codex reviews a proposal by itself, and the MFA decide page shows the owner whether it is ready, not ready, or ready with remarks. This proposal is the mctl-api half. The worker that runs on the owner's own Mac with their own ChatGPT Plus plan is a separate proposal; it uses the contract in design.md.

## Authority

This proposal authorizes nothing: no implementer, no code, no identity, no configuration change. Each slice needs a separate owner GO. `.status.yaml` stays `proposed`.

## Scope

In: modes `off` and `observe`, deciding which proposals may be sent, job and findings storage, claim, findings and fail routes, the review host principal, the decide-page panel.

Out: blocking approve without PASS, the audited override, any `enforce` value, issue text that is not publicly readable, re-requesting a review by hand, the worker itself.

In both modes approve, reject, abandon, grant creation and grant spending behave exactly as today.

## Owner decisions carried from #891

Automatic pull worker. Blocking with audited override comes later, and reject is never blocked. Review is required by a server-side allowlist or a label. Private repository text goes to the provider only if explicitly listed.

## Preconditions from the #891 proposal

None of these is treated as met or replaced here. Their current state is UNVERIFIED.

- Before slice 1: reconcile in #908 where the mode setting lives (this design puts it in mctl-api values), and amend #891 for the differences below.
- Before the first claim (slice 2): #910 admits the accepted verdict and the relevant policy rows, #986 is ready, the #908 authorization dependencies are met, and the owner approves a separate observe change.

Differences that the amendment must accept or reject:

- Slice 1 sets `observe` before #910 and #986, because it sends nothing.
- mctl-api seals the receipt itself (design.md). Observe verdicts are shown before any receipt exists, and public worker ingestion, which #891 expects to be ready, stays off.
- #891 rechecks policy and dependencies before each job and each result. Here the owner rechecks on the schedule below and withdraws with mode `off`.

## Policy basis (an interpretation, not a legal conclusion)

OpenAI Sign in with ChatGPT terms, https://openai.com/policies/sign-in-with-chatgpt-terms/, effective 2026-11-04, section 3.1, quoted as read on 2026-12-07:

- "Requests must be for the authenticated user and arise from their activity or expressly authorized automations or background processes."
- "Obtain express consent before background use."
- "Requests must originate from the user's local runtime or a remote runtime only that user controls."
- "Another user's activity must not trigger requests to the authenticated user's account."
- "Use the user's plan only for the application they connected."

The consumer terms for the EEA, Switzerland and the UK separately forbid "automatically or programmatically extracting data or Output" with no stated carve-out. On 2026-12-07 the owner accepted proceeding for personal use, reading the specific SIWC terms as permitting consented background use. This reading serves as the dated source that #891 requires for unattended use.

Re-check both texts before `observe` is enabled, whenever either shows a new effective date, and at least every 90 days. If the permission is gone, narrower or unreadable, set the mode to `off`.

## Acceptance

Eligibility. A job is queued only when all of these are observed true. Anything missing, empty or unreadable queues nothing.

- The mode is `observe`.
- The subject is a pending `mctl-agents-approve` grant with a `sha256:` artifact hash, the newest of its execution, and that execution is the only open `temporal` execution of its workflow.
- The source issue is derived from the execution's server-recorded workflow id, never from proposal text. The `source` in `.status.yaml` must agree with it.
- Required: the repository is on the server-side allowlist, or the issue carries the review label and the latest `labeled` event for it was made by an id on the initiator list.
- Initiator: the issue author's numeric GitHub id is on the initiator list, and mctl-api itself proved and recorded that a listed principal's start created the workflow run that owns the grant's execution. Otherwise the reason is `initiator_not_owner` or `initiator_unknown` and nothing is sent.
- Data boundary: the issue title and body are readable anonymously. This slice has no other way to read an issue, so private repository text is never sent, listed or not.
- The proposal files read at one pinned mctl-gitops commit hash to the grant's artifact hash, and the evidence is within the S1 limit of 256 KiB (design.md). It is never truncated.

Triggering

- At most one job is ever queued per grant. An issue edit, comment, label or page view never queues one.
- An eligibility refusal is final for that grant, except read failures and the other conditions that design.md lists as retried.

Limits, reserved by the server at claim

- One job claimed at a time, three claims per rolling 24 hours, a 300-second model deadline, no second attempt for a job, one configured model with no fallback.

Identity

- The review host principal can call only claim and `whoami`. Findings and fail accept only the job token returned by that claim, for that job.
- The host principal has no admin, tenant, group or service permission.

Verdict display (decide page, after MFA sign-in only)

| State | When |
|---|---|
| Ready | `PASS`, no findings, current |
| Ready with notes | `PASS`, only P3 findings, current |
| Not ready | `CHANGES_REQUESTED`: a P0, P1 or P2 finding or an unmet criterion, current |
| Not checked yet | no job yet, queued, running, or review not required (the page says which) |
| Could not check | `NEEDS_HUMAN`, `UNOBSERVABLE`, failed, expired or closed job, a refused eligibility rule, or any read error (the page says which) |
| Stale | the issue title or body changed since the review, or the only review is for another content digest and the current one has no job or check record yet |

- A read error outranks stale, and stale outranks a result. "Could not observe" is never shown as ready or as no findings.
- Known findings stay visible under a "Could not check" or "Stale" headline, labelled as not current.
- A failure, timeout or panic while building the panel renders "Could not check" and leaves the buttons and their behaviour unchanged.
- With mode `off` the page is the same as today's.

Privacy

- Findings and staged evidence stay in the mctl-api database. They are never written to GitHub or GitOps and are not logged.
- Initiator lists and the host identity are not committed to mctl-gitops.
