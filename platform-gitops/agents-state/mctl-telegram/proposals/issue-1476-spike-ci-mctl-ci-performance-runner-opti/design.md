# Design: issue-1476-spike-ci-mctl-ci-performance-runner-opti

This is a research design. Its deliverable is a source-pinned evidence report and a ranked,
gated recommendation. It changes no workflow, ruleset, runner or code. Implementation of
any option needs a separate, content-bound approval after independent review.

## Current state

Pinned source: clone HEAD `8074a2b7e6bddbc49af745c2982a919a9c022729` (merge of #1567).

### Workflows (read in the clone)

- `.github/workflows/build.yml` triggers on `pull_request: branches: [main]` only. It has no `push`, no `merge_group`, no `concurrency` block and no path filters. It runs 16 jobs, all on GitHub-hosted runners:
  - `test` (ubuntu-latest, with a Postgres 17.2 service container pinned by digest), steps in order: `actions/cache/restore` of `~/.cache/go-build` and `~/go/pkg/mod` (key `go-race-<os>-<hash(go.sum)>-<sha>`, with restore-key prefixes), then `go vet ./...`, `go vet -tags livetg ./internal/telegram/`, `go build ./...`, `go test -race -timeout 20m ./...`, the node Workspace handshake tests, the PA S1 closing gate (`go test -count=1 ./docs -run S1Manifest`), vet and `-race` tests of the nested modules `test/glovo-poc` and `provider/glovo`, and the "postgres-backed tests must not skip" guard (expects at least 14 PASS).
  - `cross-build`; `test-cross-platform (macos-latest|windows-latest)`, a matrix that was deliberately kept separate so the check named `test` keeps its name; `product-updates` (with `fetch-depth: 0`); `assistant-materialize`; `publish-script`; `agent-worker-self-update`; `gate-889-sampler`; `govulncheck`; `promtool-check`; `lint-grafana-json`; and the image jobs `docker`, `docker-agent-worker`, `docker-glovo-mcp` and `docker-glovo-provider-worker`. All image jobs are no-push and use per-scope `type=gha` caches.
  - The workflow comments document one constraint every option must keep: converting a required job into a matrix renames its check (for example to `test (ubuntu-latest)`), and the required check `test` or `docker` would then never report.
- `.github/workflows/go-cache.yml` runs on `push` to main and on `workflow_dispatch`, with `concurrency: go-cache, cancel-in-progress: true`. It warms the root module only: `go test -race -count=1 -run '^$' ./...`. It saves one cache per commit and deletes the superseded `go-race-*` entries because the repository is at its cache quota. The nested modules `test/glovo-poc` (depends on `go.temporal.io/sdk`) and `provider/glovo` are not warmed, and the key hashes only the root `go.sum`.
- `.github/workflows/codeql.yml` runs on pull_request, push and a schedule. `release-please.yml` runs on push to main and dispatches release-deploy for the Telegram image, the `agent-worker-managed` and `agent-worker-pa` images (`Dockerfile.agent-worker`) and, only when `services/labs/glovo-mcp/values.yaml` exists on gitops main, `glovo-mcp`.

### Components (S3 inventory, read in the clone)

| Component | Dockerfile | Go module | Release/deploy |
|---|---|---|---|
| Telegram MCP server | `Dockerfile` | root `go.mod` | release-please, then `services/labs/mctl-telegram` |
| Agent worker (PA, managed) | `Dockerfile.agent-worker` | root | release-please, then `agent-worker-pa`, `agent-worker-managed` |
| Glovo MCP facade | `Dockerfile.glovo-mcp` (copies `cmd/glovo-mcp` plus the whole `internal/`) | root | guarded dispatch, skipped while its gitops values are absent |
| Glovo fake-provider worker | `Dockerfile.glovo-provider-worker` (nested module only) | `provider/glovo/go.mod` | none ("Nothing releases or deploys this image") |
| Glovo PoC tests | none | `test/glovo-poc/go.mod` | none |

`Dockerfile.glovo-mcp` copies the whole `internal/` tree, so the Glovo MCP facade shares the
root module and its internal packages with Telegram. It is therefore not an independent
component for CI routing: any `internal/**` change must still build it. Only
`provider/glovo` and `test/glovo-poc` are module-isolated.

### Test-code shape (read in the clone)

| Package dir | Top-level `func Test` | `t.Parallel()` | `time.Sleep` in tests |
|---|---|---|---|
| internal/pa | 380 | 0 | 14 |
| internal/db | 611 | 0 | 12 |
| cmd/server | 123 | 0 | 6 |
| internal/oauth | 392 | 0 | 8 |

### Measured baseline (read-only GitHub API, collected 2026-11-29)

Sample: the 100 most recent `build.yml` runs (`gh run list -w build.yml -L 100`), created
2026-11-26T18:39:27Z to 2026-11-29T20:22:43Z. Coverage of that sample:

- Events: 100 `pull_request`. There were 0 push and 0 merge_group runs, because the workflow has no such triggers.
- Run conclusions: 90 success, 10 failure, 0 cancelled. One run was on attempt 2; all others were on attempt 1. Job data was retrieved for 100 of 100 runs, with 0 missing timestamps.
- Job conclusions:
  - `test`: 92 success, 8 failure.
  - `test-cross-platform (macos-latest)`: 93 success, 7 failure.
  - `product-updates`: 98 success, 2 failure.
  - Every other job: 100 success.
  - These failures are not yet classified as real or flaky (task 3).
- Every job ran in runner group "GitHub Actions" (hosted).

Measured latencies, in minutes:

| Measure | p50 | p90 | p95 | max |
|---|---|---|---|---|
| Run created to last job done (success runs, n=90) | 27.15 | 34.47 | 36.48 | 66.9 (run-level updatedAt) |
| `test` execution | 25.3 | 29.15 | 29.67 | 32.28 |
| `test` queue (created to started) | 0.32 | 8.2 | 9.87 | 16.87 |
| `go test -race ./...` step | 21.5 | 24.58 | 25.05 | 27.1 |
| `actions/cache/restore` step | 1.78 | 2.32 | 2.38 | 3.13 |
| nested-module vet+test (4 steps combined, p50) | about 1.1 | | | |
| `go vet` + `go build` steps (p50) | about 0.6 | | | |
| `test-cross-platform (macos-latest)` execution | 7.05 | 10.35 | 11.07 | 17.0 |
| `docker` execution | 2.85 | 3.32 | 3.45 | 3.93 |
| `docker-glovo-mcp` execution | 1.45 | 1.92 | 2.0 | 2.15 |
| `docker-glovo-provider-worker` execution | 0.93 | 1.23 | 1.27 | 1.38 |
| `product-updates` execution | 1.0 | 1.08 | 1.1 | 1.3 |

Further measured facts:

- **Last-finishing job:** `test` in 90 of 90 successful runs.
- **Job-minute total:** about 4,866 job-minutes over the 100 runs, so about 48.7 per run. Of each run's total, `test` takes about 25, macOS about 7, and the two Glovo jobs together about 2.4.
- **Queue wait:** p90 queue wait is 5 to 10 min for every Linux job. That is shared-runner saturation, which correlates with #2993; causation is not established.
- **Slowest packages in one log:** the `test` job of run 46306164399 (job 141481855631) gives these `ok` timings under `-race` with packages running concurrently: `internal/pa` 929.3 s, `internal/db` 601.4 s, `cmd/server` 564.2 s, `internal/oauth` 303.1 s, `internal/mcp` 246.0 s and `internal/agentapi` 152.5 s. The log shows 108 `ok` packages. These are package wall times. `internal/pa` takes about 77% of the 20 m per-package `-timeout`; the job itself has no explicit `timeout-minutes`, so the 360-minute default applies.
- **Cache hit:** that same log shows "Cache restored from key: go-race-Linux-221f...-d05079b1...", a restore-key prefix hit from a main commit, not an exact hit. Hit rates across the sample are not yet measured (task 2).
- **PR #1475 (run 45466703355):** every job was created at 19:06:36Z. `test` ran from 19:06:47 to 19:27:21 (20.6 min) and was the last required job to finish; the owner's 19:20 UTC (20:20 CET) snapshot fell inside it. `docker` finished at 19:09:28 and `product-updates` at 19:07:21. macOS ran from 19:06:36 and was cancelled at 19:21:37; the reason is unknown.
- **Release PR #1481 (run 45792964722):** `test` ran from 09:32:51 to 10:00:18 (27.5 min). `docker-glovo-mcp` (09:32:55 to 09:34:01) and `docker-glovo-provider-worker` (09:32:55 to 09:33:14) ran in parallel, finished about 26 min before `test`, and so are measured as not on the critical path.

Deployed state checked:

- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram/values.yaml`: image `ghcr.io/mctlhq/mctl-telegram`, tag `0.156.0`, so the Telegram server deploys to tenant `labs`.
- `$MCTL_GITOPS_ROOT/services/labs/`: `agent-worker-pa`, `agent-worker-managed`, `mctl-telegram-preview` and the agent-worker preview services exist. No `glovo-mcp` or glovo values.yaml was found under `services/`, which matches the release-please guard skipping the Glovo dispatch.
- `$MCTL_GITOPS_ROOT/governance/` holds no repo-specific required-check data for mctl-telegram.
- GitHub `branches/main/protection/required_status_checks`: 403, not readable. GitHub `rules/branches/main`: `[]`, treated as unknown, not as absent.
- mctl MCP tools were not needed for runtime state. This spike concerns CI, not the deployed runtime.

## Proposed solution

Run the spike as four read-only research workstreams plus one gated pilot. The pilot needs
no runner minutes unless it is separately approved.

1. **Evidence harness (local, zero runner minutes).** A scratch-only script, kept outside the repo and later attached to the report, does the following:
   - pulls `gh run list` and `actions/runs/{id}/jobs` for N ≤ 100 `build.yml` runs;
   - records each run's `head_sha` and workflow file revision;
   - computes queue, execution and critical-path percentiles per job and per event;
   - computes stale-run counts (runs superseded by a newer push on the same PR head ref) and cache-hit classes (exact, prefix or miss) parsed from `test` logs;
   - parses `go test` `ok <pkg> <dur>` lines from the `test` logs of at least 20 runs to rank packages by p50 and p95.

   Raw JSON and the script are attached so a reviewer can reproduce every number.
2. **Critical-path model (local simulation).** From the per-package durations, simulate:
   - **(a)** package sharding into K shard jobs (K = 2, 3, 4) with greedy bin packing, each shard paying the measured setup overhead (cache restore about 1.8 min, Postgres container about 0.35 min);
   - **(b)** isolating `internal/pa` as its own shard;
   - **(c)** the theoretical floor, which is the slowest single package.

   Under the current layout the floor is set by `internal/pa` (about 15.5 min, measured under contention). The model must report that contention-free `internal/pa` time is unknown until measured.
3. **Ranked options and verdicts** (see Alternatives for the dropped ones):
   - **O1. Test sharding with a fail-closed aggregate `test` (AMEND to GO after the pilot).**
     - Mechanism: shard jobs plus one job literally named `test` with `needs: [shards...]`, `if: always()`. It fails unless every `needs.*.result == 'success'`.
     - Placement: the Postgres service, the no-skip guard (with its floor of at least 14) and the PA S1 gate move together into the shard that holds `internal/db` and `internal/oauth`. The nested modules go into their own shard. `-race` stays on every shard.
     - Expected gain (estimate, not measured): `test` execution p50 drops from 25.3 to about 17-19 min.
     - Cost (estimate): about +4-6 runner minutes per run for duplicated setup. Monetary cost is assumed $0 on public standard runners, pending #2993.
     - Main risks: a renamed required check, a silently dropped package (mitigated by an "every package assigned exactly once" assertion via `go list ./...`), and more queue slots per run under #2993 saturation.
   - **O2. `internal/pa` and `cmd/server` test-time reduction (AMEND, follow-up implementation).**
     - Profile per-test durations with `go test -race -json`, locally or in the pilot.
     - Classify sleeps, real timers and serialized fixtures. Candidates: `t.Parallel()` only where a test shares no global state, and fake clocks in place of `time.Sleep`.
     - This lowers the O1 floor. It needs per-test review because no test in these packages uses `t.Parallel()` today, and adding it can expose hidden shared state, which is a flake risk.
   - **O3. Warm the nested modules in `go-cache.yml` (GO for a small follow-up).** Extend the cache key and warm step to `test/glovo-poc` and `provider/glovo`. Expected gain is at most about 1 min. Both modules currently take about 1.1 min in total, so this is low value and low risk.
   - **O4. `concurrency` on `build.yml` for `pull_request` (AMEND).** Use `group: build-${{ github.event.pull_request.number }}` with `cancel-in-progress: true`. This affects only superseded heads of the same PR; the current HEAD and the push-to-main workflows are untouched. Before any verdict:
     - quantify stale runs from the evidence harness;
     - confirm whether merge_group exists (open question);
     - get #2993 to agree, because it changes queue demand org-wide.
   - **O5. Selective, component-aware CI (DEFER).**
     - The Glovo jobs are measured off the critical path, about 26 min before `test` on #1481, and cost about 2.4 runner minutes per run.
     - `Dockerfile.glovo-mcp` depends on all of `internal/`, so only `provider/glovo` and `test/glovo-poc` could ever be routed away. Any routing must run the full build for unknown paths, `go.mod`/`go.sum`, Dockerfiles, `.github/**`, the toolchain and auth/crypto code.
     - Release-only PRs (CHANGELOG.md and `.release-please-manifest.json`) could only skip work if the tested tree for that exact merge base were provably identical and current. GitHub required checks give no such evidence today, so this stays DEFER.
     - Latency gain is near zero; the only saving is runner minutes during saturation.
   - **O6. Intel Mac mini as a self-hosted runner (DEFER, routed to #2993).**
     - Need: macOS is not required and not on the critical path (p95 11.07 min against 29.67 min for `test`).
     - Architecture: `macos-latest` is Apple Silicon arm64 on GitHub today (verify in #2993), and an Intel host cannot replace native arm64 tests.
     - Security: a persistent host must never run fork or untrusted PR code. It would be limited to trusted triggers, ephemeral or VM-isolated runners, no keychain, home directory or private network access, and a dedicated runner group with hosted fallback.
     - No registration happens in this spike.
   - **O7. Larger hosted runners (DEFER, owned by #2993).** Paid larger runners could cut `-race` compile and test time, but they are an infrastructure spend decision and outside the zero-spend budget.
4. **Target.**
   - The issue's target is a p95 critical path at or below 25.5 min (30% below 36.48). Queue wait alone contributes up to about 10 min at p95, so O1 by itself is estimated not to reach it.
   - The proposed target: O1 plus O2 on the execution path, with queue saturation tracked as a #2993 dependency. Execution p95 and queue p95 are reported separately so that no improvement is attributed to the wrong cause.
   - No improvement is claimed before a controlled validation.
5. **Gated benchmark design (only after independent review and explicit approval).**
   - **Budget:** the hard aggregate cap is 100 runner minutes. A baseline `test`-only run costs about 25 min (measured p50), and a 4-shard variant about 50-60 min (estimate), so at most one baseline/variant pair fits. The result is therefore a pilot or feasibility result, not a validated p95.
   - **Execution:**
     - a `workflow_dispatch`-only workflow on a non-protected scratch branch, triggered by trusted users only;
     - synthetic inputs only, no secrets: `permissions: contents: read`, `TEST_DATABASE_URL` only for the local service container, no live Telegram;
     - `timeout-minutes` on every job, a pre-dispatch budget check that fails closed, and a ledger of runner minutes consumed;
     - the queue-regression tolerance is agreed with #2993 beforehand (for example, no dispatch while the org queue p90 exceeds the baseline).
   - **Negative tests:** each injected failure must end with the aggregate red:
     - a shard fails;
     - a shard is skipped;
     - a shard is cancelled;
     - a shard times out;
     - a package is left unassigned;
     - the Postgres no-skip guard is triggered by an unset `TEST_DATABASE_URL`.
   - **Routing fixtures (for O5, simulated locally on `git diff --name-only` lists):** Telegram-only, Glovo-only (`provider/glovo/**`), shared dependency (`internal/**`), `go.sum`, workflow edit, release-only, unknown path, rename across components, and merge-group context. Every case other than the module-isolated Glovo ones must resolve to a full build.
   - **Rollback:** the pilot workflow is deleted by reverting its branch. Production `build.yml` is untouched throughout.

## Alternatives

- **Convert `test` into a matrix.** Dropped. The workflow comments document that a matrix renames the required check to `test (...)`, after which `test` never reports and every PR blocks. O1's aggregate job keeps the name.
- **Lower `-race` scope, or move Postgres/PA S1/nested tests to optional jobs.** Dropped. The issue forbids relaxing mandatory checks, and `build.yml` comments explain each of these exists because a skip used to stay green.
- **Path filters (`on.pull_request.paths`) on `build.yml`.** Dropped. A filtered-out workflow leaves required checks pending, or green-by-absence under rulesets. That is the false-green the issue forbids.
- **Extract Glovo into mctlhq/mctl-glovo now.** Dropped. The Glovo jobs are measured off the critical path, `Dockerfile.glovo-mcp` depends on the root `internal/` tree, and migration is out of scope. Re-evaluate only with ownership evidence.

## Platform impact

- **Migrations and backward compatibility:** none. Research writes only report artifacts; no repo, workflow, ruleset or runner changes.
- **Resource impact:** historical analysis uses read-only API calls and zero runner minutes. An approved pilot uses at most 100 runner minutes and $0 incremental spend.
- **Risks and mitigations:**
  - Misattributing queue saturation to slow tests. Mitigation: report queue and execution separately and correlate with #2993 instead of asserting causation.
  - Single-log package ranking. Mitigation: at least 20 logs and p50/p95 per package.
  - A small pilot read as proof. Mitigation: label it "pilot, not validated".
  - Hidden shared state exposed by `t.Parallel()` (O2). Mitigation: per-test review and repeated `-count` runs locally before any proposal.
  - Required-check contract drift. Mitigation: the aggregate fail-closed design plus negative tests.
- **Governance:** research approval (GO_RESEARCH, granted 2026-11-29) is separate from implementation approval. Each of O1 to O4 becomes its own implementation proposal with its own human grant.
