# Design: issue-1182-fix-devloop-register-mctl-rules-as-a-non

## Current state

Service registries in `config/settings.py` (clone at `c8ddcc4`):

- `SERVICES` is the list of valid investigator and implementer targets: 19 entries ending with
  `mctl-support` and `mctl-glovo`. It does not contain `mctl-rules`.
- `SERVICE_TENANTS` maps each service to its canonical WorkItem tenant. Every entry is
  `PLATFORM_TENANT = "mctl"`, and the comment documents why (#636): mctl-api dedupes open work per
  `(tenant, external_key)`, and Telegram opens items in `mctl` whatever the deployment
  namespace. `tenant_for_service()` returns `None` for an unmapped service.
- `NON_ROTATING_SERVICES`: `ROTATING_SERVICES = [s for s in SERVICES if s not in NON_ROTATING_SERVICES]`.
  Rotation reads `agents/<svc>/CLAUDE.md`, so a service with no scaffold must be non-rotating.
- Each issue-driven entry has a comment block above `SERVICES` explaining it (newton-mcp-gateway,
  mctl-claude-remote, mctl-alice, mctl-glovo, mctl-support).

Consumers that reject an unknown service:

- `orchestrator/temporal/activities/canonical_execution.py`: `tenant_for_service(service.lower())` is
  `None`, which returns `EnsuredExecution(ok=False, reason="no tenant is configured for service ...")`.
- `orchestrator/temporal/workflows/dev_loop.py` (around lines 4032-4036 on main) raises
  `ApplicationError(type=CANONICAL_EXECUTION_ERROR_TYPE="CanonicalExecutionRefused", non_retryable=True)`
  before the Investigator runs. This matches the issue's report for mctl-rules#7.
- `orchestrator/run_issue_poller.py:302-358` only dispatches refs whose `repo in SERVICES`.
- `orchestrator/run_issue_investigator.py:3526`, `run_implementer.py:6403`, `run_shepherd.py:5264`,
  `run_service_agent.py:233` and `run_all.py:129` each validate `service in SERVICES`.
- `orchestrator/policy_checkpoint.py::_push_targets` derives the `github-push-*` ALLOW targets
  `mctlhq/<svc>:*` from `SERVICES`. An unregistered repo cannot be pushed to.
- `orchestrator/run_shepherd.py` reads `SHEPHERD_FIX_ONLY_SERVICES` and `SHEPHERD_SKIP_SERVICES` from env,
  and warns about names that are not in `SERVICES`.

Tests: `tests/test_settings.py` has one test per issue-driven service
(`test_mctl_glovo_is_issue_driven_and_non_rotating`, and others). It also has
`test_every_service_has_a_work_item_tenant` and `test_an_unmapped_service_has_no_tenant_and_no_default`.
No test or CI job in this repo compares the registry with mctl-api's `internal/operations/registry.go`.
`grep` finds no drift check; the references to `registry.go` are documentation and diagram facts only.

Deployed state checked:

- `$MCTL_GITOPS_ROOT/services/labs/mctl-rules/catalog-info.yaml`: the Component `mctl-rules` is in namespace
  `labs`, with `github.com/source-repo: mctlhq/mctl-rules` and `auto-deploy: "false"`. `values.yaml` shows
  image `ghcr.io/mctlhq/mctl-rules:0.1.4` on port 3000. This confirms the deployment tenant is `labs`; it says
  nothing about the WorkItem tenant.
- `$MCTL_GITOPS_ROOT/argo-workflows/cluster-templates/cwft-mctl-agents-shepherd.yaml`:
  `SHEPHERD_FIX_ONLY_SERVICES` lists every agents-state service except mctl-academy, including the
  `mctl-openclaw` entry. It does not list `mctl-rules` or `mctl-glovo`. The comment says "A newly onboarded
  service must be added here."
- `$MCTL_GITOPS_ROOT/argo-workflows/config/image-names.txt` has `grant admins mctl-glovo` and
  `grant admins mctl-support`, and no mctl-rules line.
- The service enum in this run's mctl MCP tool schemas (`mctl_trigger_approve`, `mctl_trigger_implementer`,
  `mctl_trigger_shepherd`, `mctl_trigger_reconcile`) is the deployed mirror of mctl-api `registry.go`. It
  contains `mctl-support` but neither `mctl-rules` nor `mctl-glovo`. This corroborates the issue.
- `mctl_get_repo_binding(mctlhq/mctl-rules)` and `mctl_get_dev_loop(dev-loop-mctlhq-mctl-rules-7)` were
  refused because they are outside this run's investigate scope. The failed run's history and the API
  binding could not be observed; that gap is recorded under Open questions in requirements.md.

## Proposed solution

### 1. Register mctl-rules (mctl-agents, the code change)

In `config/settings.py`:

- Append `"mctl-rules"` to `SERVICES` after `mctl-glovo`.
- Add `"mctl-rules": PLATFORM_TENANT` to `SERVICE_TENANTS`.
- Add `"mctl-rules"` to `NON_ROTATING_SERVICES`.
- Add a comment block in the established style. It should say: issue-driven only (mctlhq/mctl-rules#7/#8);
  deployed in `labs`, but WorkItems live in `mctl` per #636; no `agents/mctl-rules/` scaffold, so the
  service must not enter `ROTATING_SERVICES`; the generic implementer covers it; and no production
  linking or default authorization is implied.

The change does not add mctl-rules to `SERVICES_NEEDING_SIBLING_ACCESS` (`orchestrator/options.py`), and
adds no scaffold. All consumers listed above pick up the service automatically, because they read
`SERVICES` or `tenant_for_service`. That covers poller, investigator, implementer, shepherd and
push policy validation in one place.

### 2. Registry export and drift check (mctl-agents)

- New `scripts/export_service_registry.py` writes `config/service-registry.json`. The file is sorted
  and deterministic: `{"services": [...], "tenants": {...}, "non_rotating": [...]}`.
- New test `tests/test_service_registry_export.py` asserts that the checked-in JSON equals a fresh
  export. Editing `settings.py` without regenerating fails CI, so the export cannot go stale.
- New `scripts/check_service_registry_drift.py` takes an agents export and a mctl-api `registry.go`
  file, parses the operation service enum (the quoted string list in the agents-operation `enum`
  block), and diffs the two sets. It exits non-zero and lists the services present on only one side.
  A reviewed allowlist file, `config/service-registry-drift-allowlist.json`, records known exceptions,
  each with an issue URL; on first landing it holds `mctl-glovo`. An allowlist entry that no longer
  drifts also fails, so the list cannot rot.
- Offline tests use fixture copies of `registry.go` under `tests/fixtures/registry_drift/`: one aligned
  copy, one missing `mctl-rules`, and one with an extra service. They are the negative mutation tests.
- A live check is added to `.github/workflows/pr-validation.yml` as a non-required job at first. It
  fetches `mctlhq/mctl-api` `internal/operations/registry.go` at `main` with the existing workflow
  token, if that token can read mctl-api; otherwise the job is skipped with a notice. It runs the
  drift script. The job is promoted to required after one green week. Ownership and typed diagnostics
  are coordinated with #1114: this proposal ships only the comparison, and #1114 owns admission
  errors.

### 3. Coordinated changes outside this repo (tracked, not implemented here)

- mctl-api: add `mctl-rules` to the service enum in `internal/operations/registry.go`, to the
  operations that list it (approve, implementer, shepherd, reconcile; not single-service), to the
  MCP enums and to the tests. This is a separate PR in mctl-api and must merge and deploy before any
  mctl-rules canary.
- mctl-gitops: add `mctl-rules` to `SHEPHERD_FIX_ONLY_SERVICES` in `cwft-mctl-agents-shepherd.yaml`,
  following the stated "newly onboarded service" rule. This is a separate PR.
- Release order: the mctl-api PR, then the mctl-agents release through release-please, prepull and
  the worker rollout, then the gitops shepherd list. After that, an operator runs one approved
  canary on a fresh, low-risk mctl-rules issue, never #7.

### Recovery of the failed run (documentation only)

Add a short section to the docs next to the DevLoop runbook. If no runbook file exists, the PR body
carries this text instead. The section says that a DevLoop refused with `CanonicalExecutionRefused` is
terminal and is not restarted automatically. After registration, recovery is a new, explicitly
approved trigger on a new issue, or on the same issue only by an operator decision. Nothing in this
change touches `dev-loop-mctlhq-mctl-rules-7`.

## Alternatives

- **Default tenant for unmapped services.** Rejected. #636 deliberately made an unmapped service a hard
  failure, because a wrong tenant splits one issue into two WorkItems across surfaces.
- **Derive `SERVICES` from the GitOps catalog (`github.com/source-repo` annotations).** Rejected. It would
  silently authorize push and implement for every deployed repo, and the issue explicitly forbids
  automatic authorization from the catalog.
- **Make mctl-api the single source and fetch it at runtime.** Rejected for now. It adds a runtime
  network dependency to every gate, including the policy checkpoint, and moves the fail-closed
  semantics into an availability question. A CI-time drift check gives the same safety without that
  risk.
- **Add mctl-rules with a scaffold and rotation.** Rejected. Nothing asks for a proactive rotation, and
  adding one without a scaffold breaks the weekly run.

## Platform impact

- Migrations: none. The change touches config and tests only, with no schema or state change.
- Backward compatibility: purely additive. Other services are unaffected, and `ROTATING_SERVICES` is
  unchanged.
- Resource impact: none until a mctl-rules issue is labelled. Each DevLoop costs about $3 for the
  Investigator.
- Risks and mitigations:
  - The agents release deploys before mctl-api knows `mctl-rules`. The investigation then succeeds, but
    approve, implement and shepherd are refused by the API enum. Mitigation: the mctl-api PR goes
    first, and no canary runs until both are deployed. A refusal there fails closed; it does not cause
    a wrong action.
  - The shepherd is not configured for mctl-rules, so it would default to full ownership, including
    merge. Mitigation: the gitops fix-only PR lands before any mctl-rules PR exists.
  - The poller picks up a stale `agents:intake` label on mctl-rules#7 and starts a duplicate. Mitigation:
    the rollout checklist verifies that #7 carries no intake label. The DevLoop workflow id is
    idempotent, so the closed run is not restarted (see `mctl_trigger_issue`'s contract).
  - The drift job fails on existing mctl-glovo drift. Mitigation: an explicit allowlist entry with an
    issue link.
