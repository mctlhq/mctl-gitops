# Design: issue-1188-fix-shepherd-a-required-check-skipped-af

## Current state

Source pinned: mctlhq/mctl-agents `main` at `14ba1cfd543179216601c1c769ff2bb4dd421d68`
(2026-12-13 02:15 +0100).

- `orchestrator/run_shepherd.py::_fetch_pr_snapshot` reads one GraphQL query. For
  each CheckRun it selects `name status conclusion detailsUrl
  isRequired(pullRequestNumber:) title summary databaseId
  checkSuite{databaseId app{databaseId} workflowRun{databaseId url event file{path}
  workflow{name}}}`, from `commits(last:1){...statusCheckRollup{contexts(last:100)}}`
  (around L2221). Every node is tagged with `_commit_oid`. It then computes
  (L2350):
  ```python
  checks_green = (
      rollup_state == "SUCCESS"
      or merge_state_status in {"UNSTABLE", "HAS_HOOKS"}
      or (not rollup_state and merge_state_status == "CLEAN")
  )
  ```
  The comment says UNSTABLE means "GitHub has already confirmed required checks
  pass". That is false when a required check is SKIPPED because a `needs:`
  dependency failed: GitHub counts SKIPPED as passing.
- `MERGEABLE_STATES = {"CLEAN", "HAS_HOOKS", "UNSTABLE"}` (L613).
- `orchestrator/ci_checks.py::_read_required_checks` (L562-660) walks the
  head-pinned nodes, decides requiredness (`isRequired`, then branch protection
  `required_contexts`, then `SHEPHERD_CI_REQUIRED_OVERRIDE`), forces the Codex
  check to required, and then:
  ```python
  if conclusion in ("", "SUCCESS", "SKIPPED", "NEUTRAL"):
      continue
  if not required:
      continue
  ```
  A required SKIPPED check is therefore invisible, and the failing `test` job is
  dropped as "advisory". `CIStatus(known, head_sha, pending, blockers)` has
  `actionable` and `infrastructure` views. `_classify` maps
  CANCELLED/TIMED_OUT/STARTUP_FAILURE/... to `infrastructure` and FAILURE with
  annotations or without an infra signature to `actionable`.
  `test_ci_checks.py::test_skipped_and_neutral_required_checks_are_never_blockers`
  pins the skip short-circuit. Its docstring notes this repository emits skipped
  required checks routinely (`diagrams.yml`, `pr-validation.yml`), so a blanket
  "SKIPPED required = blocker" would wedge real PRs.
- `run_shepherd.py::decide` (L3027+) runs in this order: `address-review` when
  fresh findings or `ci.actionable` exist (payload `Blockers(findings, checks)`),
  then `ci-infra` for `ci.infrastructure`, then `ci-unknown` when `not ci.known`,
  then the head-verdict gates, then CI pending, then `merge_state_status not in
  MERGEABLE_STATES`, then `if not pr.checks_green: wait`, then the settle window,
  then `defer-merge` (fix-only) or `merge`.
- `process_one` (around L4238-4300) calls `read_required_checks(pr)` and clears
  `ci_probe_failures` whenever `ci.known`. It calls `decide()` and prints the
  tick line `merge_state=... checks_green=... ci_known=... ci_required_failed=...
  ci_checks=... -> decision`, then projects `ci_blockers` / `ci_blockers_head`
  onto `.status.yaml`. The `ci-infra` arm (L4357) re-runs via `_rerun_check_run`
  under `SHEPHERD_CI_INFRA_RERUN_MAX`. The `ci-unknown` arm (L4401) waits and
  increments `ci_probe_failures`, flipping to `review-stuck` at
  `SHEPHERD_CI_PROBE_FAILURES_MAX`. `address-review` (L4493) hands `Blockers.checks`
  to the implementer via `--review-feedback`, with `fetch_failure_logs` bounding
  log evidence.
- `ci_checks` is import-light (#149; `tests/test_worker_isolation.py`). It
  already performs bounded `gh` I/O through `orchestrator.proc.run_capturing`
  with `SHEPHERD_CI_LOG_TIMEOUT_SECONDS`. PyYAML is already a runtime dependency
  (`orchestrator/manifest.py`, `context_release.py` import `yaml`).

Deployed state checked:
- `$MCTL_GITOPS_ROOT/argo-workflows/cluster-templates/cwft-mctl-agents-shepherd.yaml`:
  the shepherd image is `ghcr.io/mctlhq/mctl-agents:1.117.7` (L124).
  `SHEPHERD_FIX_ONLY_SERVICES` lists `.github, mctl-agent, mctl-agents, mctl-alice,
  mctl-api, mctl-claude-remote, mctl-design, mctl-docs, mctl-gitops, mctl-openclaw,
  mctl-pairdesk, mctl-portal, mctl-support, mctl-telegram, mctl-web,
  newton-mcp-gateway, seerrsense`, and `SHEPHERD_SKIP_SERVICES=mctl-academy`.
  The comment there records the owner decision of 2026-12-07: portfolio is back in
  FULL mode, and its ruleset now requires both `test` and `build`. This bug
  therefore no longer bites portfolio, but in full mode it would merge in any
  repository with a single required check behind `needs:`.
- `cronworkflow-mctl-agents-shepherd.yaml`: present, and schedules the shepherd tick.
- `mctl_get_workflow_logs(mctl-agents-shepherd-7834679e)`: refused ("admin group
  membership required: workflow has no owning team"). The tick log in the issue
  was not independently observed.
- The tag `1.117.7` could not be mapped to a source SHA from this shallow clone.
  The defect is confirmed statically on `14ba1cfd`, and the deployed revision was
  not verified (see Open questions in requirements.md).

## Proposed solution

Fix the root cause inside the existing CI probe and route its result through the
existing decision arms. There is no new decision kind, no new `.status.yaml` key
and no new runtime.

### 1. Skipped-dependency analysis in `orchestrator/ci_checks.py`

Add a pure analysis step to `_read_required_checks`, run after the existing node
loop. It uses only nodes already head-pinned (`commit_oid == pr.head_sha`).

1. Collect `skipped_required`: CheckRun nodes with `status == COMPLETED`,
   `conclusion == "SKIPPED"`, effective `required` true, and not the Codex node.
   The Codex SKIPPED-on-draft case keeps its current handling.
2. Group all head-pinned CheckRun nodes by `run_id` (`workflowRun.databaseId`).
   For each skipped required node, take its run group. If the group contains a
   non-COMPLETED node, mark the CIStatus `pending`. A dependency may still be
   running, so this is not yet a legitimate skip.
3. `failed_siblings` = nodes in the same run with conclusion in
   `SKIP_CAUSE_CONCLUSIONS = {"FAILURE", "CANCELLED", "TIMED_OUT",
   "STARTUP_FAILURE", "ACTION_REQUIRED"}`. If there are none, the skip is
   legitimate (path filter or `if:`) and nothing changes. This is the common
   case, and it costs no I/O.
4. Otherwise resolve the job graph once per run id. The fetcher is injectable
   (`graph_fetcher` keyword, default `_fetch_workflow_jobs`). It reads the
   workflow file `workflow_path` through `gh api graphql
   object(expression:"<rev>:<path>"){... on Blob{text}}` with the
   `SHEPHERD_CI_LOG_TIMEOUT_SECONDS` timeout, at `rev = pr.head_sha` for
   `event == "pull_request"` and `rev = <base ref>` for `pull_request_target`.
   Any other or unknown event returns None and the case is ambiguous. It parses
   with `yaml.safe_load` and returns `{job_key: (display_name_template,
   needs_tuple)}`. Bound the read the same way as logs (`max_output_bytes`), with
   at most one fetch per distinct run per tick.
5. Pure resolution, `resolve_skip_dependency(skipped_name, failed_names, jobs)`,
   returns `"upstream"`, `"unrelated"` or `"ambiguous"`:
   - Map a check name to a job key. Strip a trailing matrix suffix ` (…)`. Match
     against `name:` when it is a literal (contains no `${{`), else against the
     job key. A reusable-workflow check `caller / callee` maps by its `caller`
     prefix. Zero or more than one match, or an expression `name:`, makes the
     case `ambiguous`.
   - Compute the transitive `needs` closure of the skipped job key. The result is
     `upstream` if any failed job key is in the closure, `unrelated` if all are
     mapped and none is in it.
   - A YAML or shape error makes the case `ambiguous`. The function never raises.
6. Outcomes:
   - `upstream`: append a `CheckBlocker` for each upstream failed sibling, built
     exactly like today's blockers (`_build_excerpt`, `_classify`), with
     `required=True` and a new defaulted field `gates: str | None` naming the
     skipped required check. Deduplicate against blockers already emitted for
     that node, since a failed sibling that is itself required is already a
     blocker. Only `gates` is added in that case.
   - `unrelated`: no blocker. A non-required failure stays advisory, as today.
   - `ambiguous`: record a `SkipEvidence(skipped, failed, run_id, head_sha,
     reason)` in a new defaulted `CIStatus.unresolved_skips: tuple = ()`.
   CIStatus gains two properties: `skip_blocked` is true when any blocker has
   `gates` set or `unresolved_skips` is non-empty, and `unresolved` returns
   `unresolved_skips`.

A truncated read still returns `known=False` before any of this runs.
Multi-workflow name collisions are handled by grouping on `run_id`: a same-named
job from another workflow or app is never in the group. A failed node from an
earlier head was already discarded by head pinning.

### 2. Decision wiring in `orchestrator/run_shepherd.py`

- `process_one`: after `ci = read_required_checks(pr)`, if `ci.known and
  ci.skip_blocked`, set `pr = dataclasses.replace(pr, checks_green=False)`.
  `PRSnapshot` is a non-frozen dataclass. The tick line then shows
  `checks_green=False` (AC1). Keep the `_fetch_pr_snapshot` heuristic for every
  other case, and correct its comment to name the skipped-dependency exception.
- Clear `ci_probe_failures` only when `ci.known and not ci.unresolved`, so that
  an ambiguous hold accumulates toward escalation.
- `decide()`:
  - `upstream` + actionable is already covered: the blocker is in
    `ci.actionable`, so the first arm returns `address-review` with
    `Blockers(findings, checks)`. The implementer gets it through the existing
    feedback path, under the existing attempt cap and follow-up policy. No
    enablement changes.
  - `upstream` + infrastructure is covered by the `ci-infra` arm, which re-runs
    the run with `--failed`. That re-runs the dependent skipped job too.
  - Add a new branch next to `not ci.known`: `if ci is not None and ci.known and
    ci.unresolved: return ("ci-unknown", list(ci.unresolved))`. The hold uses the
    existing outage counter and `review-stuck` escalation.
  - Defense in depth before the final return: `if ci is not None and
    ci.skip_blocked: return ("wait", None)`. A skipped-dependency state can never
    reach `merge` or `defer-merge`, even if some future reorder lets it past the
    earlier arms.
- `ci-unknown` arm: when the payload carries `SkipEvidence`, write notes that
  name the skipped check, the failed job, the run and the head, instead of
  "probe failed". The `review-stuck` note says that the dependency could not be
  verified, distinguishing UNKNOWN from FAIL.
- Logging: add `ci_skipped_required=<n>` to the tick line. For each gated
  blocker or unresolved skip, print one line:
  `info: pr=<repo>#<n> head=<sha8> required check '<wf> / build' SKIPPED in run
  <run_id>; depends on '<wf> / test' <CONCLUSION> (check-run <id>) -> blocker|hold
  (<reason>)`. Use names, ids and conclusions only: no excerpt, no token.
- `_format_check_name` and the implementer feedback rendering append
  ` (required '<gates>' was skipped because of it)` when `gates` is set. The
  implementer then knows why a non-required job is blocking.

### 3. Regression fixture

Add `tests/fixtures/ci_checks/portfolio-252-skipped-required.json`, a sanitized
rollup. It has head `4222af08…` (a synthetic full SHA), one workflow run with
`test` FAILURE (not required) and `build` SKIPPED (required), plus success
nodes, and a workflow YAML with `build: needs: test`. It contains no URLs beyond
the synthetic `github.com/example/...` and no tokens. The same fixture is offered
to #1201 / #1139 / mctlhq/.github#424 as an incident-to-eval candidate. That
handoff is a comment only, with no new runtime.

## Alternatives

1. **Treat every required SKIPPED as failing when the rollup is not SUCCESS.**
   This is simple, but it wedges every PR whose required check is legitimately
   skipped while an unrelated advisory check fails. This repository has such
   checks routinely (see the docstring of
   `test_skipped_and_neutral_required_checks_are_never_blockers`). It breaks AC3.
2. **Treat any failed job in the same workflow run as upstream, with no YAML
   read.** This needs no I/O, but it assumes an upstream relation the issue
   explicitly forbids assuming. A sibling job without a `needs:` link would be
   sent to the implementer as a speculative repair. It was dropped. Same-run
   failure is used only as the trigger for the YAML check, never as proof.
3. **Drop `UNSTABLE` from the `checks_green` heuristic and require
   `rollup_state == SUCCESS`.** This regresses AC3 for every repository with a
   non-required red check, and it does not hand the failed job to the
   implementer (AC2).
4. **Query the REST jobs API for dependency data.** The Actions jobs API does not
   expose `needs`, so the workflow file is the only source of the graph.

## Platform impact

- No migrations and no `.status.yaml` schema change. `ci_probe_failures` is
  reused, and new dataclass fields are defaulted, so all existing constructors
  and tests compile.
- Backward compatible on the common path: zero added API calls unless a required
  check is SKIPPED and a sibling in its run failed. Then there is at most one
  bounded GraphQL blob read per run per tick.
- Behaviour change: PRs that previously merged or defer-merged in the bad state
  now get `address-review`, `ci-infra`, or a hold. In fix-only services this is a
  feedback hand-off where follow-ups are already authorized, never an enablement.
- Import-light contract: `yaml` and `run_capturing` add no
  `claude_agent_sdk`/`run_shepherd` import to `ci_checks`. The implementer
  verifies this with `tests/test_worker_isolation.py`.
- Risks:
  - Job-name mapping misses (matrix, reusable workflows, expression names). The
    mitigation is to fall to hold, never to green, plus bounded escalation to
    `review-stuck`.
  - A YAML read that fails transiently. The mitigation is hold plus retry next
    tick, within the same outage bound.
  - The workflow at the base tip may differ from the version the run used
    (`pull_request_target`). A mismatch surfaces as unmappable, which means hold.
  - An extra `ci-infra` re-run may fire on a cancelled upstream job. This is
    bounded by `SHEPHERD_CI_INFRA_RERUN_MAX`.
- No rollout is included. Shipping requires the normal release (image tag bump in
  mctl-gitops), which is separately approved under the current release hold.
