# Spike: mctl-telegram CI performance and runner optimization (research-only)

## Context

Issue mctlhq/mctl-telegram#1476 asks for a research spike to cut the time from PR HEAD to
required checks green, and to release eligibility, without weakening correctness, security
or governance. The owner granted GO_RESEARCH on 2026-11-29 for historical analysis and a
local synthetic harness. Any controlled CI benchmark is capped at 100 runner minutes in
total, with zero incremental infrastructure spend. Product implementation, workflow or
ruleset edits, runner registration, CI reruns or cancels, migration and deployment are
all out of scope. Runner capacity and shared infrastructure are owned by
mctlhq/mctl-gitops#2993, merge queue churn by mctlhq/mctl-gitops#2931, and the reviewer
fallback by mctlhq/.github#398.

A read-only baseline taken for this proposal shows why the work matters. It covers the 100
most recent `build` runs, created 2026-11-26T18:39Z to 2026-11-29T20:22Z (details in
design.md). In every one of the 90 successful runs the last job to finish was the `test`
job of `.github/workflows/build.yml`. That job's `go test -race -timeout 20m ./...` step has
a p50 of 21.5 min, and the slowest packages under `-race` were `internal/pa` (929 s),
`internal/db` (601 s) and `cmd/server` (564 s). All other jobs, the Glovo image jobs
included, finish well before `test`. The spike must turn this into source-pinned evidence,
ranked options and an explicit GO / AMEND / DEFER recommendation. It must not claim any
achieved improvement.

## User stories

- AS the repository owner I WANT a source-pinned, reproducible baseline of `build` latency, split into queue wait, execution and critical path, SO THAT optimization decisions rest on measured data and not on anecdotes.
- AS the repository owner I WANT ranked options with expected wall-clock gain, runner minutes, cost, complexity, isolation and risk, with measured values kept apart from estimates, SO THAT I can approve or reject implementation separately from this research.
- AS a reviewer I WANT every option to keep the stable required-check contract (`test`, `docker`, `product-updates` as reported by the owner) and to fail closed, SO THAT no path filter, shard or skip can produce a pending or false-green required check.
- AS the gitops#2993 owner I WANT runner-capacity findings and the Intel Mac mini assessment routed to #2993, SO THAT this spike does not start competing infrastructure changes.
- AS a security reviewer I WANT any self-hosted runner option assessed against an explicit trust boundary, SO THAT untrusted PR code never runs on a persistent host that holds credentials.

## Acceptance criteria (EARS)

- WHEN the baseline is produced THE SYSTEM SHALL report the sample size, the selection rule (the most recent N `build.yml` runs), the time window, the workflow revision of each run, run and job IDs, and the counts of missing timestamps, cancellations, failures and reruns.
- WHEN latency is reported THE SYSTEM SHALL give p50, p90 and p95 separately for job queue wait (created to started), job execution (started to completed), and run critical path (run created to last required job completed). It SHALL group runs by event type and SHALL state when an event type (push, merge_group) has no runs.
- WHEN the baseline names a blocking job THE SYSTEM SHALL identify it from job completion timestamps. For PR #1475 (run 45466703355) this is the `test` job, completed 19:27:21 UTC.
- WHEN slow packages are reported THE SYSTEM SHALL name the log source (job ID) and keep two things apart: the per-package `go test` timeout (`-timeout 20m`) and the job wall-clock limit.
- WHEN an option is ranked THE SYSTEM SHALL state its expected critical-path change, runner-minute change, monetary cost, complexity, isolation impact and risks, and SHALL label each value as "measured" or "estimate".
- WHILE any option is evaluated THE SYSTEM SHALL keep `-race`, the PA S1 closing gate, the Postgres no-skip gate, the nested Glovo module tests, CodeQL, govulncheck and every other mandatory check at unchanged coverage.
- IF an option changes which jobs run (shards, a component matrix, path routing) THEN THE SYSTEM SHALL specify a single aggregate job that keeps the required check name and fails unless every dependency concluded `success`. A dependency that was skipped, cancelled or never reported SHALL count as failure.
- IF a change touches an unknown path, shared Go dependencies, `go.mod`/`go.sum`, a Dockerfile base, `.github/workflows/**`, the Go toolchain version, or auth/crypto/security code, or if the merge-group context is uncertain, THEN THE SYSTEM SHALL route it to the full build in every selective-CI design.
- IF the remaining benchmark budget cannot cover one complete controlled run of a variant and its baseline THEN THE SYSTEM SHALL not dispatch any run, and SHALL report a feasibility or pilot result only.
- WHEN cumulative benchmark consumption reaches 100 runner minutes across all jobs, variants and retries THE SYSTEM SHALL stop and SHALL NOT start further runs.
- IF the number of repeats is too small for a statistically adequate p95 THEN THE SYSTEM SHALL report "not validated" rather than a p95 improvement.
- WHEN the spike concludes THE SYSTEM SHALL give an explicit GO, AMEND or DEFER verdict for each of: Linux test critical path, stale-run scheduling, selective/component CI, and the optional Intel runner. Each verdict SHALL link the relevant #2993 findings.
- WHILE the research runs THE SYSTEM SHALL perform no workflow, ruleset or branch-protection edit, no runner registration, no CI rerun or cancel, no merge and no deployment.

## Out of scope

- Editing `.github/workflows/*.yml`, rulesets, branch protection or required-check settings.
- Registering, connecting or provisioning any runner, including the owner's Intel Mac mini.
- Rerunning or cancelling real CI runs, or dispatching any benchmark before independent review and a recorded budget and stop policy.
- Moving Glovo code to mctlhq/mctl-glovo or creating a new repository.
- Org-wide runner capacity and paid-plan decisions, which are owned by mctlhq/mctl-gitops#2993.
- Code changes to tests (for example adding `t.Parallel()` in `internal/pa`). These are proposed as follow-up implementation items only.

## Open questions

- Required checks could not be read: `GET /repos/mctlhq/mctl-telegram/branches/main/protection/required_status_checks` returned 403 to the investigator token, and `GET /rules/branches/main` returned `[]`, which was not taken as proof that no ruleset exists. Until an authorized reader confirms, the owner's snapshot (`test`, `docker`, `product-updates`) is treated as the required set.
- `build.yml` triggers only on `pull_request`, and all 100 sampled runs are `pull_request`. Is a merge queue enabled for `main`? If it is, how are required checks satisfied for `merge_group` refs? This decides whether merge-group latency exists for this repository at all.
- Why was the macOS job of run 45466703355 cancelled at 19:21:37 UTC? `build.yml` has no `concurrency` block, so this was not workflow-level cancel-in-progress. A manual or external cancel is assumed but unverified.
- The Intel Core i3 Mac mini's exact model, RAM, storage, macOS version, availability, and whether it is already one of the two agy-reviewer runners from #2993 are all unknown. The design assumes no extra capacity.
- Billing plan: the repository is public, so standard hosted-runner minutes are assumed free. Larger runners and the org plan are confirmed only through #2993.
