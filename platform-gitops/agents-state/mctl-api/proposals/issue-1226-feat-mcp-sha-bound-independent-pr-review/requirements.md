# SHA-bound independent PR review dispatch and status over MCP (Claude / Antigravity)

## Context

mctlhq/mctl-academy#657 (head `fb5defbe277dd8ce76e237cd324c4daafd4d007b`) had green CI/E2E, but its
review workflows were skipped. The only Antigravity (agy) receipt was for an earlier head, and the
operator's ChatGPT connector cannot call `workflow_dispatch`. Today the only way to get an independent
review on the exact current head is for a person with repository write access to use the GitHub UI or
CLI. The issue asks mctl-api to expose a narrow MCP tool, `mctl_trigger_pr_review(repository, pr_number,
head_sha, reviewer, idempotency_key)`, plus read-only status and run correlation. The tool must reuse
the formal dispatch and receipt infrastructure that already exists (mctlhq/.github `agy-formal-dispatch.yml`,
the merge-queue work in mctlhq/.github#351, and `review-gate-controller.yml`). It must never become a
generic workflow dispatcher, a gate bypass or an approval path.

Investigation found an asymmetry that shapes the whole proposal:

- **Antigravity** has a trusted entrypoint on the default branch: `mctlhq/.github/.github/workflows/agy-formal-dispatch.yml`
  (`workflow_dispatch`). Its inputs are `repository`, `pr_number`, `head_sha` (pins the head and skips if the PR moved),
  `check_name`, `gate_mode` and `queue_head_ref`/`queue_head_sha`/`queue_base_sha`. It publishes an exact-head check run
  under the Agy reviewer App identity.
- **Claude** has no `workflow_dispatch` entrypoint. `claude-review.yml` is `workflow_call` only. Callers run it on
  `pull_request` and on an `issue_comment` that contains `@claude review`, and only when the commenter has write
  permission. A comment cannot pin a SHA: the gate resolves whatever the head is when the comment is seen. A GitHub
  App bot is also not reliably an OWNER/MEMBER/COLLABORATOR commenter. So mctl-api cannot trigger a SHA-bound Claude
  review without a new trusted entrypoint in mctlhq/.github. That entrypoint is proposed separately (see Out of scope).
  This proposal builds the Claude adapter but keeps it disabled until that entrypoint exists.

## User stories

- AS a platform admin using an MCP client without GitHub Actions access I WANT to request an independent Antigravity
  (and later Claude) review of the exact current head of an allowlisted PR SO THAT a PR whose review was skipped or is
  stale can get a valid, head-bound receipt without me holding repository write credentials.
- AS a platform admin I WANT to read the status of that request (accepted, queued, running, skipped, failed, completed)
  and whether a receipt exists for the exact head, from the trusted reviewer identity, SO THAT I do not mistake a
  receipt for an old head, or a skipped run, for a review.
- AS a platform owner I WANT every dispatch to be durable, idempotent, within a quota and audited SO THAT retries,
  concurrent calls and an ambiguous GitHub answer never start duplicate paid review runs.
- AS a security reviewer I WANT the tool to accept no workflow name, ref, check name or free-form input from the
  caller SO THAT it cannot be used to dispatch arbitrary workflows, mutate branches, merge, deploy or approve.

## Acceptance criteria (EARS)

Authorization and input
- WHEN `mctl_trigger_pr_review` is called THE SYSTEM SHALL forward it to `POST /api/v1/pr-reviews` using the caller's
  own token, so that the API is the only authorization check (the same pattern as `internal/mcp/review_receipts.go`).
- IF the caller is not a human platform admin acting directly (`user.IsAdmin()` is false, `user.IsCI()` is true, or the
  call is relayed for another surface) THEN THE SYSTEM SHALL refuse with 403 `pr_review_forbidden`, write no row and
  dispatch nothing.
- IF `repository` is not in the server-side allowlist `PR_REVIEW_REPOSITORIES` THEN THE SYSTEM SHALL refuse with
  403 `pr_review_repository_not_allowed`.
- IF `reviewer` is not one of `claude`, `antigravity`, or names a reviewer whose entrypoint is not configured THEN THE
  SYSTEM SHALL refuse with 400 `pr_review_reviewer_invalid` or 409 `pr_review_reviewer_unavailable` respectively.
- IF the request body carries any field other than `repository`, `pr_number`, `head_sha`, `reviewer` and
  `idempotency_key` (for example a workflow, ref, check name, gate mode or queue field) THEN THE SYSTEM SHALL refuse
  with 400 `pr_review_unknown_field`.
- IF `head_sha` is not 40 lowercase hex characters, or `pr_number` is not a positive integer, THEN THE SYSTEM SHALL
  refuse with 400 before any GitHub call.

Exact head
- WHEN a request passes validation THE SYSTEM SHALL read the PR from GitHub (`GET /repos/{owner}/{repo}/pulls/{n}`)
  before claiming anything.
- IF the PR is closed, merged, a draft, or from a fork (head repo differs from the base repo) THEN THE SYSTEM SHALL
  refuse with 409 `pr_review_pr_not_eligible`, giving the reason.
- IF the PR's current `head.sha` differs from the supplied `head_sha` THEN THE SYSTEM SHALL refuse with 409
  `pr_review_stale_head` and return the current head, and SHALL NOT dispatch.
- IF GitHub cannot be read THEN THE SYSTEM SHALL answer 503 `pr_review_github_unavailable` (unknown, never "eligible").

Dispatch contract
- WHEN dispatching an Antigravity review THE SYSTEM SHALL call `workflow_dispatch` on exactly
  `mctlhq/.github` / `agy-formal-dispatch.yml` @ `main`, with `repository`, `pr_number`, `head_sha` set from the
  validated request, `check_name=agy-formal-review`, `gate_mode` taken from the repository's allowlist entry, and the
  three `queue_*` inputs empty. No other input values are possible.
- THE SYSTEM SHALL NEVER dispatch with `check_name=independent-review` (the merge-queue form that carries a trusted
  Claude PASS, mctlhq/.github#351).
- WHILE no trusted SHA-pinned Claude entrypoint is configured (`PR_REVIEW_CLAUDE_WORKFLOW` unset) THE SYSTEM SHALL
  refuse `reviewer=claude` with 409 `pr_review_reviewer_unavailable`, and SHALL NOT post an `@claude review` comment
  as a substitute.

Idempotency, concurrency, ambiguity
- WHEN the same caller repeats a request with the same `idempotency_key` and identical arguments THE SYSTEM SHALL
  return the original dispatch record with `replayed: true` and SHALL NOT dispatch again.
- IF the same `idempotency_key` is reused with different arguments THEN THE SYSTEM SHALL refuse with 409
  `idempotency_key_reused`.
- WHEN two requests for the same (repository, pr_number, head_sha, reviewer) arrive at the same time, including with
  different idempotency keys or on different replicas, THE SYSTEM SHALL dispatch at most once. The loser SHALL receive
  the existing record (409 `pr_review_already_dispatched` with that record).
- IF the dispatch call's outcome is unknown (timeout, connection reset, 5xx after send) THEN THE SYSTEM SHALL record the
  row as `dispatch_unknown` and SHALL NOT dispatch again for that key until reconciliation has searched the
  entrypoint's runs and found no matching run within the reconcile window.
- WHEN GitHub refuses the dispatch definitively (4xx) THE SYSTEM SHALL record `dispatch_failed` with GitHub's status.
  It SHALL map 404/403 to `pr_review_permission_denied`, noting that GitHub answers 404 for a missing `actions:write`.
  The quota slot SHALL be released.

Quota
- IF the dispatches accepted in the rolling 24h window exceed `PR_REVIEW_DAILY_LIMIT` (global) or
  `PR_REVIEW_DAILY_LIMIT_PER_ACTOR` THEN THE SYSTEM SHALL refuse with 429 `pr_review_quota_exhausted` and dispatch nothing.
- THE SYSTEM SHALL allow at most one non-failed dispatch per (repository, pr_number, head_sha, reviewer).

Audit
- WHEN a request is accepted, refused after authentication, settled, or reconciled THE SYSTEM SHALL write an audit
  event naming the actor, repository, PR number, head SHA, reviewer, idempotency key hash, outcome and (when known)
  the run ID.
- THE SYSTEM SHALL NEVER include a token or credential in a response, an audit event or a log line.

Status and receipts
- WHEN `mctl_get_pr_review_status(repository, pr_number, head_sha?, reviewer?)` is called THE SYSTEM SHALL return,
  per reviewer:
  - the dispatch record, if any;
  - the correlated run (id, URL, status, conclusion);
  - one derived state from the closed set {`not_requested`, `accepted`, `dispatch_unknown`, `queued`, `running`,
    `skipped`, `failed`, `completed`, `stale_head`, `dispatch_failed`};
  - whether a receipt exists for the exact `head_sha` from the trusted reviewer identity.
- THE SYSTEM SHALL count an Antigravity receipt only when the check run named `agy-formal-review` has `head_sha` equal
  to the requested head and `app.id` equal to the configured Agy reviewer App id. A check run or comment for any other
  head SHA SHALL be reported as `stale_receipt`, not as a receipt.
- WHEN the correlated run concluded `skipped`, or its `prepare` job judged the PR ineligible, THE SYSTEM SHALL report
  `skipped` and never `completed`.
- IF GitHub cannot be read during a status call THEN THE SYSTEM SHALL return the stored record with `observation:
  unavailable` and SHALL NOT report an unobserved run as absent or as failed.

Non-goals as invariants
- THE SYSTEM SHALL NOT merge, approve, deploy, push, create or delete branches, write check runs or statuses, or
  change branch protection or required checks through this feature.

## Out of scope

- A new trusted Claude `workflow_dispatch` entrypoint in mctlhq/.github (for example `claude-formal-dispatch.yml`
  with a `head_sha` pin). This needs a separate issue and PR in mctlhq/.github, filed only after approval. This
  proposal only ships the disabled adapter and the contract it expects.
- Any change to `agy-formal-dispatch.yml`, `agy-formal-review.yml`, `review-gate-controller.yml`, or the merge-queue
  work of mctlhq/.github#351, mctlhq/.github#437 and mctlhq/mctl-agents#1132.
- Changes to the GitHub App's production permissions, Helm values or gitops values, and any production rollout. Each
  needs its own approval.
- Tenant (non-admin) self-service. The first version is limited to admins (see Open questions).
- Writing PR-review receipts into the Tier A `review_receipts` store (`internal/reviewstore`). That contract has no PR
  subject kind today.
- Merge-queue (`merge_group`) dispatch and `check_name=independent-review`.

## Open questions

- **GitHub App permissions (not observed).** It is unknown whether the installation token mounted through
  `githubAppTokenSecret` / `GITHUB_APP_TOKEN_FILE` has:
  - `actions: write` on `mctlhq/.github`;
  - `pull_requests: read` and `checks: read` on the target repositories.

  The deployed values were not observable (see design.md). The implementation is built against mocks. The real
  permission check is a rollout task that needs separate approval.
- Which mctl tenant owns platform repositories such as `mctlhq/mctl-academy`? Version 1 avoids this by being
  admin-only with a server-side repository allowlist. If tenant self-service is wanted, the policy (repo binding
  through `repoBoundToTeam` and a minimum tenant role) needs an owner decision.
- `agy-formal-dispatch.yml` requires a "same-owner public repository installed on the reviewer App". Is
  `mctlhq/mctl-academy` installed on the Agy reviewer App, and in the `AGY_REVIEW_GATE_REPOS` variable? This was not
  observed.
- Does `agy-formal-review.yml`'s `prepare` step refuse to start a second run when an exact-head `agy-formal-review`
  check already exists? If it does not, the mctl-side uniqueness constraint is the only duplicate guard. The design
  assumes that.
- Run correlation: does `workflow_dispatch` with `return_run_details: true` return a run id on GitHub.com for this App?
  If not, correlation falls back to matching the entrypoint's deterministic `run-name`.
- Which `gate_mode` (enforce or shadow) applies per repository? It is taken from the allowlist entry. The default is
  `shadow` until an owner sets it.
