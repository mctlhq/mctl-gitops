# Tasks: issue-1476-spike-ci-mctl-ci-performance-runner-opti

All tasks are research only. No task edits `.github/workflows/*`, rulesets, branch
protection or runners, and no task reruns, cancels, merges or deploys.

- [ ] 1. Build the evidence harness: a scratch script that pulls `gh run list -w build.yml -L 100` and `actions/runs/{id}/jobs` and records run and job IDs, `head_sha`, event, attempt, the workflow file revision and all timestamps. DoD: the raw JSON and script are attached to the report; re-running the script reproduces the design.md baseline table (p50 27.15 / p95 36.48 critical path; `test` execution p50 25.3) within the same sample window.
- [ ] 2. (depends on 1) Download `test` job logs for at least 20 successful runs. Parse each `ok <pkg> <dur>` line and the "Cache restored from key" line. DoD: per-package p50/p95 for the top 15 packages (`internal/pa`, `internal/db` and `cmd/server` expected at the top); cache-hit classes (exact, prefix or miss) with counts; the 20m per-package `-timeout` and the job wall-clock limit reported as separate figures.
- [ ] 3. (depends on 1) Classify the 8 `test` failures, the 7 macOS failures and the 2 `product-updates` failures in the sample as real or flaky, using log signatures and whether the same `head_sha` later passed. DoD: a table with each run ID, the failing test or step and its classification; anything that cannot be classified is listed as "unknown".
- [ ] 4. (depends on 1) Measure stale work: runs whose PR head was superseded by a newer push while they were still queued or running, and the runner minutes they spent. DoD: count, minutes and percentage of the sample, which together form the evidence for or against O4.
- [ ] 5. Record the required-check and governance facts through an authorized read-only reader: required status contexts, any rulesets, whether a merge queue is enabled, and why the macOS job of run 45466703355 was cancelled. DoD: the facts are recorded with their source, or explicitly marked "permission unavailable" (the investigator token got 403 on branch protection).
- [ ] 6. (depends on 2) Local critical-path simulation of O1: bin-pack the measured package durations into K = 2, 3 and 4 shards, add measured setup overhead, and keep the Postgres guard, PA S1 and nested modules in fixed shards. DoD: estimated `test` p50/p95 for each K, the `internal/pa` floor, and the runner-minute delta per run, all labelled "estimate".
- [ ] 7. (depends on 2) Local per-test profile of `internal/pa` and `cmd/server` with `go test -race -json -count=1` against a local Postgres. No secrets are used. DoD: the top 20 slow tests with the reason for each (sleep, timer, fixture or compute), and the candidates for O2 listed with their shared-state risk.
- [ ] 8. S3 component inventory and routing model: map each Dockerfile, Go module and release path (as in the design.md table); write path-to-component rules in which every unknown or shared path routes to the full build. DoD: a routing table, plus the fixture results from T4.
- [ ] 9. (depends on 5) Coordinate with mctlhq/mctl-gitops#2993: queue-saturation correlation, hosted-runner architecture of `macos-latest`, billing for public and larger runners, the Intel Mac mini facts, and the queue-regression tolerance for any pilot. Link mctlhq/mctl-gitops#2931 and mctlhq/.github#398. DoD: a comment on #2993 with findings and no infrastructure change requested by this spike.
- [ ] 10. (depends on 6, 7, 9; requires independent review plus a separate content-bound human grant) Optional pilot of O1 on a `workflow_dispatch`-only scratch workflow. It enforces a pre-dispatch budget check (at most 100 runner minutes in total), sets `timeout-minutes` on every job and keeps a consumption ledger. DoD: either one baseline/variant pair reported as "pilot, not validated", or a fail-closed "not dispatched: budget insufficient" record.
- [ ] 11. (depends on 1-9, and 10 if run) Final report with ranked options O1-O7, measured and estimated values in separate columns, and GO / AMEND / DEFER verdicts for each of: Linux test path, stale-run scheduling, selective CI and the Intel runner. It ends with an independent-review checklist. DoD: the report is published on the issue; implementation approval is requested separately for each item.

## Tests

- [ ] T1. Reproducibility: a second reviewer re-runs the harness from task 1 on the same run IDs and gets identical percentiles.
- [ ] T2. Aggregate fail-closed (simulation, then pilot if approved): for each injected case (a shard fails, is skipped, is cancelled, times out, or reports nothing), the aggregate `test` result is failure. Every package from `go list ./...` (root, `test/glovo-poc`, `provider/glovo`) is assigned to exactly one shard.
- [ ] T3. Coverage invariants hold in any variant: `-race` on every Go test shard; the PA S1 closing gate runs; the Postgres guard still demands at least 14 PASS with no SKIP; govulncheck and CodeQL are unchanged.
- [ ] T4. Routing fixtures: run the routing rules on these synthetic diff lists:
  - Telegram-only `internal/telegram/x.go`: full build, because it is shared with `Dockerfile.glovo-mcp`;
  - Glovo-only `provider/glovo/x.go`;
  - shared `internal/db/x.go`: full;
  - `go.sum`: full;
  - `.github/workflows/build.yml`: full;
  - release-only (`CHANGELOG.md`, `.release-please-manifest.json`): full, under the current DEFER verdict;
  - unknown `newdir/x`: full;
  - a rename from `provider/glovo/a` to `internal/a`: full;
  - merge-group context: full.

  Each must produce the expected component set.
- [ ] T5. Budget guard: a dry run with the ledger set to 80 used minutes and a 55-minute variant estimate refuses to dispatch.

## Rollback

The research changes nothing in the repository, rulesets or runners. To roll back, delete
the scratch harness and the report artifacts. If the optional pilot (task 10) was approved
and run, delete its scratch branch and workflow. Production `build.yml` and `go-cache.yml`
are never modified by this spike. Any later implementation of O1-O4 must ship as its own PR
with a single-revert rollback that restores the current `test` job unchanged.
