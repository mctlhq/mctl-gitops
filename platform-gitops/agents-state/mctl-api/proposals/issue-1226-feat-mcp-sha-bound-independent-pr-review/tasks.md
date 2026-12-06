# Tasks: issue-1226-feat-mcp-sha-bound-independent-pr-review

Precondition: this proposal is approved on the DevLoop decide page. No production enablement, App permission change or
validation dispatch is part of these tasks. Those need a separate rollout approval.

- [ ] 1. Add `internal/prreview` policy: `Reviewer`, the pinned `Entrypoint` per reviewer, parsing of
  `PR_REVIEW_REPOSITORIES` (`mctlhq/` owner only, `enforce|shadow`, default `shadow`), and `BuildInputs`.
  - DoD: antigravity inputs are exactly `{repository, pr_number, head_sha, check_name=agy-formal-review, gate_mode,
    queue_head_ref="", queue_head_sha="", queue_base_sha=""}`.
  - DoD: claude is unavailable while `PR_REVIEW_CLAUDE_WORKFLOW` is empty.
  - DoD: unit tests pass.
- [ ] 2. Add the `pr_review_dispatches` Postgres store (depends on 1). It holds the idempotent migration, `Claim`
  (ON CONFLICT replay or existing-live-row), the compare-and-set `Settle`, `CountSince`, the stale-claim to
  `dispatch_unknown` rule, and `Reconcile` transitions.
  - DoD: the partial unique index on (repository, pr_number, head_sha, reviewer) excludes `dispatch_failed`.
  - DoD: concurrency tests against `TEST_DATABASE_URL` pass under `go test -p 1`.
- [ ] 3. Add `prreview.PRReader` and its HTTP implementation (bounded bodies, typed unavailable/malformed errors) for
  the PR, workflow runs, run jobs, check runs and reviews.
  - DoD: httptest-backed tests cover every endpoint, error mapping, and that no token appears in an error string.
- [ ] 4. Add `POST /api/v1/pr-reviews` in `internal/api/handlers_pr_review.go`, plus its route in `router.go`
  (depends on 1-3). It uses the strict decode and the refuse, claim, re-read head, dispatch, detached settle order,
  reusing the `WorkflowDispatcher` interface.
  - DoD: every error code in requirements.md is returned by a test.
  - DoD: an audit event is written for accept, refuse, settle and reconcile, with actor, repo, PR, head, reviewer,
    run id and key hash.
- [ ] 5. Add `GET /api/v1/pr-reviews` status with run correlation (run id, else exact deterministic run-name),
  `dispatch_unknown` reconciliation (never auto-redispatch), derived state, exact-head receipt with the App-id check,
  `stale_receipts`, and `observation: unavailable` (depends on 2-4).
  - DoD: all derived states are covered by tests.
- [ ] 6. Add the MCP tools `mctl_trigger_pr_review` and `mctl_get_pr_review_status` in `internal/mcp/pr_review.go`,
  registered in `server.go` (depends on 4-5). Update `recordedHints` and the tool count in `annotations_test.go` and
  `server_test.go`. Add the trigger to `governedAgentTools` (`agent_receipt_gate.go`) and the status tool to the
  read-only set.
  - DoD: `go test -p 1 ./internal/mcp/...` passes.
  - DoD: the tool descriptions state the exact-head, allowlist and no-merge/approve/bypass rules.
- [ ] 7. Wire the feature in `cmd/api/main.go` with defaults off (`PR_REVIEW_*` variables, nil-interface discipline),
  plus the optional Helm values in `helm/values.yaml` with empty defaults (depends on 4-6).
  - DoD: with `PR_REVIEW_ENABLED` unset, both routes answer 503 `pr_review_disabled`.
  - DoD: `helm/render_test.go` passes.
- [ ] 8. Write `docs/pr-review-dispatch.md`. It documents the verified `agy-formal-dispatch.yml` input contract and
  run-name, the state machine, the least-privilege App permission set, the rollout checklist, and the handoff
  contract for a future trusted Claude entrypoint (a separate mctlhq/.github issue, filed only after approval).
  - DoD: reviewed in the implementation PR.
- [ ] 9. Run `go fmt`, `go vet` and `golangci-lint`, then the full `go test -p 1 ./...`.
  - DoD: clean.
  - DoD: the implementation PR passes the existing required checks and gets an independent review. Merging is left to
    the normal gate.

## Tests

All GitHub interaction is mocked (`httptest` for the reader, a fake `WorkflowDispatcher`).

- [ ] T1. Authorization: a non-admin, a CI caller (`IsCI`) and a relayed caller each get 403. The fake dispatcher
  records zero calls and no row is written.
- [ ] T2. Allowlist and reviewer:
  - an unlisted repo, or a non-`mctlhq` owner → 403;
  - an unknown reviewer → 400;
  - `claude` with no configured entrypoint → 409 `pr_review_reviewer_unavailable`, with no comment posted and no
    dispatch.
- [ ] T3. Arbitrary input: a body with `workflow`, `ref`, `check_name`, `gate_mode` or `queue_head_sha` → 400
  `pr_review_unknown_field`. A dispatched input map never contains `independent-review` (property test over the
  allowlist).
- [ ] T4. Stale head: the PR head differs from `head_sha` → 409 `pr_review_stale_head` with the current head, and no
  dispatch. The head moves between the first read and the pre-dispatch read → no dispatch, and the row settles
  `dispatch_failed` (stale).
- [ ] T5. PR not eligible: closed, merged, draft or fork → 409 `pr_review_pr_not_eligible`. A GitHub read failure → 503,
  never eligible.
- [ ] T6. Duplicate calls:
  - same key and args → replay with one dispatch;
  - same key with different args → 409 `idempotency_key_reused`;
  - different keys for the same head and reviewer → second gets 409 `pr_review_already_dispatched`, still one dispatch.
- [ ] T7. Concurrency: N goroutines on separate connections call `Claim` for the same head and reviewer, and exactly one
  dispatches (Postgres-backed).
- [ ] T8. Ambiguous dispatch:
  - The dispatcher times out → `dispatch_unknown`, and a retry does not dispatch.
  - The status call finds a run with the exact run-name → `dispatched` with the run id.
  - No run after the reconcile window → `dispatch_failed`/`not_started`, and only then does a new request dispatch
    once.
- [ ] T9. Skipped workflow: the run concluded `skipped`, or `prepare` succeeded and `review` was skipped → state
  `skipped`, never `completed`, and no receipt.
- [ ] T10. Stale receipt: an `agy-formal-review` check exists only on an older head (the mctl-academy#657 shape) →
  `receipt: null`, with the old head listed in `stale_receipts`. A check on the exact head from a different `app.id` is
  not a receipt.
- [ ] T11. Permission denial: the dispatcher returns a 404 or 403 error → `dispatch_failed`,
  `pr_review_permission_denied`, quota slot released, and the token never appears in the response, log or audit
  (asserted by scanning the captured output).
- [ ] T12. Budget: the global and per-actor caps return 429 `pr_review_quota_exhausted` before any claim or dispatch,
  and `dispatch_failed` rows do not count.
- [ ] T13. Audit: an accepted request, a refused request and a reconcile each produce an event containing actor, repo,
  PR, head, reviewer and (when known) run id, and no credential.
- [ ] T14. MCP: the tool count and hints match `recordedHints`. The trigger is governed and the status tool is
  read-only. Both forward the caller's token to the right route (mock API server).
- [ ] T15. Disabled by default: with no configuration, both routes answer 503 and `main` starts cleanly.

## Rollback

- The feature ships disabled (`PR_REVIEW_ENABLED=false`, empty allowlist). Rolling back a deployed enablement means
  unsetting `PR_REVIEW_ENABLED` or emptying `PR_REVIEW_REPOSITORIES`. The routes then answer 503 at once, with no
  redeploy of other components.
- A code rollback is a revert of the implementation PR and a normal mctl-api release. The `pr_review_dispatches` table
  is additive and unused by anything else, so it can stay, or be dropped in a follow-up.
- Dispatched GitHub runs are not affected by a rollback. They are ordinary `agy-formal-dispatch` runs that publish (or
  skip) through the existing trusted workflow, and they can be cancelled in the GitHub UI if needed.
- No App permission, branch protection or required-check change is made by this proposal, so there is nothing to
  restore there.
