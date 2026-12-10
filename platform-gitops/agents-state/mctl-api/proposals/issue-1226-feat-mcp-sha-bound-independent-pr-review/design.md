# Design: issue-1226-feat-mcp-sha-bound-independent-pr-review

## Current state

### mctl-api (read in the clone)

- **Workflow dispatch.** `internal/ghactions/dispatch.go`
  - `Dispatcher.Dispatch(ctx, owner, repo, workflowFile, ref, inputs)` POSTs
    `/repos/{o}/{r}/actions/workflows/{f}/dispatches`.
  - It treats 204 as success and returns no run id.
  - It names the 404 ambiguity (a missing file and a missing `actions:write` look the same).
  - It validates path segments against an allowlist.
  - It reads the token per call from a `ghtoken.Source`.

  It is reached through the `WorkflowDispatcher` interface in `internal/api/interfaces.go` (around line 153). It is
  wired in `cmd/api/main.go` (around line 1069) only when `cfg.GitOpsActionsToken` is set. `actionsTokenSource()`
  prefers `GITHUB_APP_TOKEN_FILE`, a re-minted App installation token mounted by `helm/values.yaml`
  `githubAppTokenSecret`, then falls back to `GITOPS_ACTIONS_TOKEN`.
- **Existing dispatch handlers.**
  - `internal/api/handlers_portal_server_auth.go` (`DispatchPortalServerAuthApply`) pins every workflow input
    server-side.
  - `internal/api/handlers_release_window_execute.go` (`ExecuteReleaseWindow`) uses the pattern this design reuses:
    1. Refuse everything refusable first.
    2. Claim with a compare-and-set (`workitems.Store.ClaimReleaseWindowApproval`, reclaim after
       `ReleaseWindowReclaimAfter` = 10m).
    3. Dispatch.
    4. Settle on a context detached from the request (`settleContext`).

  It restricts callers with `!user.IsAdmin() || user.IsCI()`.
- **MCP surface.**
  - `internal/mcp/server.go` registers tools via `srv.AddTool(...)`.
  - `toolTriggerPortalServerAuthApply` (around line 3204) forwards to the API with `s.apiPost` and no caller-supplied
    inputs.
  - `internal/mcp/review_receipts.go` forwards with the caller's token, so the API is the only authorization check.
  - `internal/mcp/annotations_test.go` `recordedHints` pins every tool's read-only, destructive and idempotent hints
    and the exact tool count. `TestReadOnlyToolsAreTheRecordedSet` pins the portal read-only allowlist.
  - `internal/mcp/agent_receipt_gate.go` lists governed (approval-required) agent tools, including every
    `mctl_trigger_*` tool.
- **Review receipts.** `internal/reviewreceipts/types.go` ports the Tier A contract. Its subject kinds are only
  `proposal` and `spike_report`; there is no PR subject. `internal/reviewstore` persists requests and receipts in
  Postgres (`CREATE TABLE IF NOT EXISTS review_requests/review_receipts` in `store.go`). `GET /api/v1/review-gate`
  evaluates them. None of this covers PR-head reviews, so it is not reused for PR receipts.
- **GitHub reads.** `internal/deployanalyze/github.go` (`HTTPReader`, bounded bodies, typed `ErrGitHubUnavailable` /
  `ErrGitHubMalformed`) and `internal/api/build_repo_gate.go` (`repoBoundToTeam`, `repoIsPublic`) show the house style
  for GitHub REST reads: a bounded client, never "absent" on error. Nothing reads a PR's head over REST today.
  `internal/api/handlers_github_webhook.go` only ingests `pull_request` events into `events.PullRequestFacts`.
- **Audit.** `AuditLog = audit.Log` (`internal/api/interfaces.go`).

### Workflow contracts (read from GitHub with `gh api`, mctlhq/.github@main)

- `agy-formal-dispatch.yml` is the formal Antigravity entrypoint.
  - Trigger: `workflow_dispatch`. Inputs: `repository` (default `mctlhq/mctl-gitops`), `pr_number` (number),
    `head_sha` ("pins, skips if PR moved"), `check_name` (default `agy-formal-review`; `independent-review` is the
    merge-queue form), `gate_mode` (default `enforce`), and `queue_head_ref` / `queue_head_sha` / `queue_base_sha`
    (from #351).
  - `run-name`: `Agy formal review {repository}#{pr_number} @ {head_sha} [{check_name}:{gate_mode}]`. This is
    deterministic, which makes it usable for correlation.
  - It calls `agy-formal-review.yml`. That workflow mints an isolated Agy reviewer App token and runs
    `agy_review_publish.py` in `prepare` mode. That step validates policy and starts the exact-head check, and outputs
    `eligible`. The workflow then publishes only a complete current-head verdict as the `check_name` check run.
- `claude-review.yml` is `on: workflow_call` only. Callers (for example mctl-academy's `claude-review.yml`, pinned
  `@ace500c1...`) trigger it on `pull_request` and on an `issue_comment` that contains `@claude review`. The gate
  requires an OWNER/MEMBER/COLLABORATOR association and `collaborators/{commenter}/permission` in admin/maintain/write.
  On a comment it resolves the head with `gh pr view` at run time, so the head is not pinned. Its verdict is a PR
  review with `commit_id=<sha>` and the body `Reviewed head=<sha> base=<sha>`.
- `review-gate-controller.yml` is a scheduled and `workflow_dispatch` orchestrator. It writes `independent-review` on a
  verified Claude PASS and itself dispatches `agy-formal-dispatch` on Claude `NO_VERDICT_TRANSIENT` or `SELF_EDIT`.
- Evidence: mctlhq/mctl-academy#657 is OPEN with head `fb5defbe277dd8ce76e237cd324c4daafd4d007b`, which matches the
  issue.

Deployed state checked:
- `mctl_get_service_config(team=admins, service=mctl-api)` returned an error: "service not found: admins/mctl-api".
  mctl-api is not a catalogue service, so its deployed config was not observable through this tool.
- `$MCTL_GITOPS_ROOT/services/*/`: there is no `mctl-api` directory under admins, karabu, labs, namax66 or redloop.
- `platform-gitops/infra-components/mctl-platform/mctl-api/` holds only `c2-machine-users.yaml`, `oidc-zitadel.yaml`,
  `orchestrator-devloop.yaml` and `zitadel-hook.yaml`. None sets `githubAppTokenSecret` or `GITOPS_ACTIONS_TOKEN`.
- Result: whether production mounts a GitHub App token, and which permissions that App has, was **not observed**. It is
  recorded under Open questions in requirements.md and is not assumed to be either present or absent.
- `gh api repos/mctlhq/.github/contents/.github/workflows/*` showed the workflow contracts above.
  `gh pr view 657 -R mctlhq/mctl-academy` returned OPEN at head `fb5defbe...`.

## Proposed solution

Add a narrow two-tool feature, `prreview`, behind its own routes. It reuses `ghactions.Dispatcher` and the
release-window claim/dispatch/settle discipline.

### 1. Package `internal/prreview` (pure policy plus store)

- `Reviewer` enum: `claude`, `antigravity`.
- `Entrypoint{Owner, Repo, Workflow, Ref}` per reviewer:
  - **antigravity**: pinned constant `mctlhq/.github`, `agy-formal-dispatch.yml`, `main`. Overridable only by server
    configuration, never by request.
  - **claude**: empty unless `PR_REVIEW_CLAUDE_WORKFLOW` is set. An empty value means the reviewer is unavailable.
- `Policy`, loaded from `PR_REVIEW_REPOSITORIES`: a comma-separated list of `owner/repo[:enforce|shadow]` entries,
  `shadow` by default. Owner must be `mctlhq`. Unknown repositories are refused.
- `BuildInputs(reviewer, req, policyEntry) map[string]string` is the **only** place inputs are made.
  - For antigravity it returns exactly `{repository, pr_number, head_sha, check_name: "agy-formal-review", gate_mode}`
    with empty `queue_*`.
  - A unit test asserts the key set byte for byte.
- `Store` (Postgres, migration in the same `CREATE TABLE IF NOT EXISTS` style as `reviewstore`), table `pr_review_dispatches`:
  - Columns: `id` (`prd_<hex>`), `actor`, `idempotency_key_hash`, `request_hash`, `repository`, `pr_number`, `head_sha`,
    `reviewer`, `entrypoint`, `inputs_json`, `state`, `claimed_at`, `dispatched_at`, `settled_at`, `run_id`, `run_url`,
    `github_status`, `last_error`, `created_at`, `updated_at`.
  - `UNIQUE (actor, idempotency_key_hash)` for replay.
  - Partial unique index `(repository, pr_number, head_sha, reviewer) WHERE state <> 'dispatch_failed'`: at most one
    live dispatch per exact head and reviewer, across replicas.
  - `Claim()` inserts with `state='claimed'`, using `ON CONFLICT` to return the existing row.
  - `Settle(id, outcome)` uses a compare-and-set from `claimed` to `dispatched` | `dispatch_failed` | `dispatch_unknown`.
  - `CountSince(window, actor)` serves the quota checks.
  - A claim stuck in `claimed` past `ClaimReclaimAfter` (10m) is treated as `dispatch_unknown`, not re-dispatched blindly.

### 2. GitHub reads, `internal/prreview/github.go`

`PRReader` interface plus an HTTP implementation modelled on `deployanalyze.HTTPReader` (bounded bodies, typed errors):
- `PullRequest(repo, n)` returns `{state, merged, draft, head.sha, head.repo.full_name, base.repo.full_name}`.
- `WorkflowRuns(entrypoint, createdSince)` reads `GET /repos/mctlhq/.github/actions/workflows/{file}/runs?event=workflow_dispatch&created>=`.
- `Run(id)` and `RunJobs(id)` detect a skipped review (the `prepare` job succeeded with the `review` job skipped).
- `CheckRuns(repo, sha, name)` reads `agy-formal-review` with `app.id`.
- `Reviews(repo, n)` serves the Claude adapter (`commit_id == head_sha`, author equals the configured Claude reviewer
  login, body contains `Reviewed head=<sha>`).

The reader uses the same `ghtoken.Source`. This needs read scopes on the target repositories and `actions: read` on
mctlhq/.github.

### 3. API: `internal/api/handlers_pr_review.go`, routes in `internal/api/router.go`

`POST /api/v1/pr-reviews`. Each step refuses before anything is written; refusals after authentication are audited.

1. Authenticate. Require `user.IsAdmin() && !user.IsCI()` and not relayed.
2. Decode strictly (`DisallowUnknownFields`) and validate shapes.
3. Check the repository allowlist and that the reviewer is available.
4. Check the dispatcher and reader are configured; otherwise answer 503.
5. Read the PR. Check open, not draft, same-repo head, and `head.sha == head_sha`; otherwise answer 409 with the current
   head.
6. Check quota with `CountSince`.
7. Claim via `Store.Claim`. A replay returns 200 with `replayed: true`. A live row for the same head and reviewer
   returns 409 `pr_review_already_dispatched` with that row.
8. Re-read the PR head immediately before dispatch, which narrows the race with a push. If it moved, settle
   `dispatch_failed`/`stale_head` without dispatching.
9. `Dispatcher.Dispatch(entrypoint..., BuildInputs(...))`.
10. Settle on a detached context:
    - 204 → `dispatched`.
    - 4xx → `dispatch_failed`; 404/403 map to `pr_review_permission_denied`.
    - Transport error, timeout or 5xx → `dispatch_unknown`.
11. Audit and return 202 with `{id, state, reviewer, repository, pr_number, head_sha, runs_url}`.

`GET /api/v1/pr-reviews?repository=&pr_number=&head_sha=&reviewer=` (admin only) loads rows, then lazily reconciles
and correlates:
- **Correlation.** Use the run id when known. Otherwise list the entrypoint's `workflow_dispatch` runs created at or
  after `claimed_at - 1m` and match `display_title` exactly against the deterministic run-name
  `Agy formal review {repo}#{n} @ {sha} [agy-formal-review:{mode}]`. Persist the first match as `run_id`.
  - Several matches stay unresolved: the earliest is reported and `ambiguous_runs` counts the rest.
  - If `return_run_details` is confirmed to return a run id, it is stored at dispatch and this search becomes a
    fallback.
- **`dispatch_unknown` reconciliation.**
  - A match moves the row to `dispatched` with the run id.
  - No match after `PR_REVIEW_RECONCILE_WINDOW` (default 10m) moves it to `dispatch_failed`/`not_started`. This frees
    the head for one new request by a person.
  - It is **never** re-dispatched automatically.
- **Derived state.**
  - Run `queued`/`waiting` → `queued`; `in_progress` → `running`.
  - Conclusion `skipped`, or `review` job skipped → `skipped`.
  - Failure, cancelled or timed out → `failed`; success → `completed`.
  - Current PR head differs from the row's `head_sha` → `stale_head`, as an overlay flag.
- **Receipt.**
  - Antigravity: `agy-formal-review` check runs on the exact head whose `app.id` equals `PR_REVIEW_AGY_APP_ID`, with
    conclusion and `html_url`.
  - Any `agy-formal-review` check on other heads of the same PR is reported in `stale_receipts`.
  - A completed run with no exact-head receipt is reported as `completed_without_receipt`, never as reviewed.
- **GitHub unreadable.** Return the stored row with `observation: "unavailable"` and a reason.

### 4. MCP: `internal/mcp/pr_review.go`, registered in `server.go`

- `mctl_trigger_pr_review(repository, pr_number, head_sha, reviewer, idempotency_key)`
  - Hints: ReadOnly=false, Destructive=false (it only starts a gated review run that writes no code), Idempotent=true
    (keyed).
  - Forwards to the POST with the caller's token.
  - Its description states the allowlist, the exact-head rule, and that it never merges, approves or bypasses a gate.
- `mctl_get_pr_review_status(repository, pr_number, head_sha?, reviewer?)`
  - Hints: ReadOnly=true.
  - Forwards to the GET.
- Bookkeeping:
  - Add both tools to `recordedHints` and the tool-count expectation.
  - Add the trigger to `governedAgentTools` in `agent_receipt_gate.go`, so an agent needs an approval.
  - Add the status tool to the read-only allowlist set pinned by `TestReadOnlyToolsAreTheRecordedSet`.

### 5. Wiring and configuration (`cmd/api/main.go`, `helm/values.yaml`, defaults off)

- New environment variables: `PR_REVIEW_ENABLED` (default `false`), `PR_REVIEW_REPOSITORIES` (default empty),
  `PR_REVIEW_DAILY_LIMIT` (default 20), `PR_REVIEW_DAILY_LIMIT_PER_ACTOR` (default 10), `PR_REVIEW_AGY_APP_ID`,
  `PR_REVIEW_CLAUDE_WORKFLOW` (default empty), `PR_REVIEW_CLAUDE_REVIEWER_LOGIN`, `PR_REVIEW_RECONCILE_WINDOW`.
- Both routes answer 503 `pr_review_disabled` unless enabled and configured. The same nil-interface discipline
  documented at main.go:1063 applies.
- No Helm or gitops values are changed in production by this proposal.

### 6. Documentation

Add `docs/pr-review-dispatch.md`. It covers:
- the exact input contract;
- the state machine;
- the least-privilege permission set the App needs: `actions: write` on mctlhq/.github only; `pull_requests: read`,
  `checks: read` and `metadata: read` on allowlisted repositories; `actions: read` on mctlhq/.github;
- the handoff for the separate Claude entrypoint. That entrypoint needs `head_sha` pinning, skip-if-moved, a trusted
  identity, and a deterministic run-name in the form `Claude formal review {repo}#{n} @ {sha}`.

### Independent review and approval gate

- The implementation PR must pass the existing required checks and receive an independent review. This feature does
  not change who reviews mctl-api itself.
- Implementation starts only after this proposal is approved on the DevLoop decide page.
- Production enablement needs a second, separate approval: allowlist values, the App permission change if one is
  needed, and a controlled validation on one approved PR.

## Alternatives

1. **Post an `@claude review` / agy comment as the mctl App.** Rejected.
   - The comment gate requires an OWNER/MEMBER/COLLABORATOR author with write permission, so a bot comment is
     unreliable.
   - The comment resolves whatever the head is at run time, so it is not SHA-bound.
   - It would grant mctl-api `issues: write` on every target repository.
2. **Dispatch `review-gate-controller.yml` with `repository`/`pr_number`, `dry_run=false`.** Rejected.
   - The controller is an orchestrator with `actions: write` and check-writing authority.
   - It decides by its own policy whether to dispatch agy, it cannot pin a caller head, and it cannot start Claude.
   - Exposing it widens authority (it writes `independent-review`) instead of narrowing it.
3. **Generic `mctl_dispatch_workflow(repo, workflow, ref, inputs)` with an allowlist.** Rejected because the issue
   forbids generic dispatch. Allowlisting caller-supplied inputs still leaves `check_name=independent-review` and
   `queue_*` reachable unless every value is server-built. Pinning per reviewer is simpler and provably narrower.
4. **Store PR receipts in the Tier A `reviewstore`.** Deferred. The contract has no PR subject kind, and adding one is a
   cross-repo contract change (mctl-agents `review_receipts.py`, ADR 025). GitHub check runs and reviews from the
   trusted reviewer identity are already the head-bound receipts.

## Platform impact

- **Migration.** One additive Postgres table and its indexes. It is created idempotently at startup like
  `reviewstore`. No existing table changes.
- **Backward compatibility.** Two new MCP tools and two new routes. Existing tools are unchanged. The tool-count and
  hint tests are updated.
- **Default off.** The routes answer 503 until `PR_REVIEW_ENABLED` and an allowlist are set, and the Claude adapter is
  inert until a trusted entrypoint exists.
- **Resource impact.** For each status call, up to five small GitHub GETs, bounded by the client timeout and capped
  bodies. Each trigger makes one POST. Paid reviewer quota is bounded by the daily caps and one live dispatch per
  head and reviewer.
- **Risks and mitigations.**
  - *Duplicate paid runs from retries or ambiguity.* Mitigated by:
    - the partial unique index;
    - idempotency keys;
    - the `dispatch_unknown` state that is never auto-retried;
    - run-name correlation before freeing a head.
  - *Push between check and dispatch.* Mitigated by a second head read just before dispatch, and by the entrypoint's
    own `head_sha` pin and skip-if-moved.
  - *Privilege creep.*
    - Inputs are server-built only.
    - `check_name` is fixed to `agy-formal-review`.
    - The entrypoint is constant.
    - The token is never echoed (as already in `ghactions`).
    - The trigger is a governed agent tool, and human admins only may call it.
  - *Misreading a receipt.* A receipt counts only on the exact head with the configured App id. Old-head checks are
    labelled `stale_receipts`.
  - *Unknown production App permissions.* The feature ships disabled. Verifying and changing permissions is a separate,
    approved rollout step, and 404/403 surface as `pr_review_permission_denied`.
