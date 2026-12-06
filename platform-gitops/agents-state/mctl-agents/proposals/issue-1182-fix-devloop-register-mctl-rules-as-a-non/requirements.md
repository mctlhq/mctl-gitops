# Register mctl-rules as a non-rotating DevLoop target and align the cross-repo service registries

## Context

`mctlhq/mctl-rules` (a business rules platform, deployed as `labs/mctl-rules`) cannot be worked on by
the DevLoop. Its first run, `dev-loop-mctlhq-mctl-rules-7`, failed before the Investigator
started. `mctl-rules` is absent from all three hand-maintained registries in `config/settings.py`:
`SERVICES`, `SERVICE_TENANTS` and `NON_ROTATING_SERVICES`. The `ensure_canonical_execution`
activity (`orchestrator/temporal/activities/canonical_execution.py`) refuses an unmapped service
with `no tenant is configured for service ...`. `DevLoopWorkflow`
(`orchestrator/temporal/workflows/dev_loop.py`, `CANONICAL_EXECUTION_ERROR_TYPE`) then fails
with a non-retryable `CanonicalExecutionRefused`. Other gates reject the service too: the issue
poller, the investigator and implementer CLIs, the shepherd and the push policy all key on
`SERVICES`. mctl-api's mirror enum (`internal/operations/registry.go`) also lacks `mctl-rules`. So
even after the agents side is fixed, the approve, implementer, shepherd and reconcile operations
would refuse it.

The fix follows the precedent for issue-driven targets with no scaffold (#601; the
`newton-mcp-gateway`, `mctl-alice`, `mctl-support` and `mctl-glovo` entries). Register the service
with the canonical WorkItem tenant `mctl`, not its deployment namespace `labs` (#636). Keep it out
of the proactive rotation. Make the cross-repo registry drift that caused this failure detectable
in CI. Recovering mctl-rules#7 is out of scope; that work continues on the existing
mctlhq/mctl-rules#8.

## User stories

- AS a platform operator I WANT an `agents:intake` issue in mctlhq/mctl-rules to start a DevLoop that reaches the Investigator SO THAT mctl-rules work can go through the normal propose, approve, implement and shepherd path.
- AS the owner of the WorkItem model I WANT a mctl-rules issue to open its WorkItem in tenant `mctl` SO THAT the Telegram, MCP and DevLoop surfaces dedupe to one item per issue.
- AS a maintainer I WANT CI to fail when the mctl-agents service registry and the mctl-api operation enum diverge SO THAT the next newly registered repo does not fail silently halfway down the pipeline.
- AS an operator I WANT the proactive researcher, analyst and spec-writer rotation to keep skipping repos with no `agents/<svc>/` scaffold SO THAT a registration does not break the weekly run.

## Acceptance criteria (EARS)

- WHEN `tenant_for_service("mctl-rules")` is called THE SYSTEM SHALL return `PLATFORM_TENANT` (`"mctl"`).
- WHEN the DevLoop `ensure_canonical_execution` activity runs for an issue URL in `mctlhq/mctl-rules` THE SYSTEM SHALL resolve or create the WorkItem in tenant `mctl` and SHALL NOT return `no tenant is configured`.
- IF an issue URL names a repo that is not in `SERVICES` / `SERVICE_TENANTS` THEN THE SYSTEM SHALL keep refusing it with a non-retryable `CanonicalExecutionRefused` and SHALL NOT fall back to a default tenant.
- WHILE `mctl-rules` has no `agents/mctl-rules/` scaffold THE SYSTEM SHALL list it in `NON_ROTATING_SERVICES` and SHALL NOT include it in `ROTATING_SERVICES`.
- WHEN `run_issue_poller.py`, `run_issue_investigator.py`, `run_implementer.py --service mctl-rules` or `run_shepherd.py --service mctl-rules` validates its service argument THE SYSTEM SHALL accept `mctl-rules`.
- WHEN the implementer pushes `feat/agents-<slug>` to `mctlhq/mctl-rules` THE SYSTEM SHALL match the `github-push-*` policy rules derived from `SERVICES` (`orchestrator/policy_checkpoint.py::_push_targets`).
- WHEN the service registry in `config/settings.py` changes THE SYSTEM SHALL regenerate a checked-in, deterministic registry export. A test SHALL fail if that export is stale.
- IF the mctl-agents registry export and the mctl-api operation service enum disagree THEN the drift check SHALL fail and name each service that is present on only one side.
- WHEN the drift check runs against a mutated fixture (a service removed from either side) THE SYSTEM SHALL fail. These are negative mutation tests.
- WHILE this change is rolled out THE SYSTEM SHALL NOT restart, re-signal or resume `dev-loop-mctlhq-mctl-rules-7`.

## Out of scope

- Recovering or restarting the failed run of mctl-rules#7. Its remediation stays on mctlhq/mctl-rules#8, and no duplicate implementer is started for #7.
- Adding an `agents/mctl-rules/` scaffold, a proactive rotation or a single-service (`mctl_trigger_single_service`) enum entry.
- Typed admission and diagnostics for unknown services. That work is owned by #1114 and is only coordinated with here.
- Deriving the agents registry automatically from the GitOps catalog, or any default tenant.
- Widening scope to `mctl-glovo` in mctl-api or the shepherd lists. The drift is reported, but resolving it is a separate decision (see Open questions).
- Any production rollout or new DevLoop execution. This proposal authorizes code and test changes only; releases pass the normal review, prepull and worker rollout gates.

## Open questions

- Tenant: the issue asks to confirm `mctl` as the canonical WorkItem tenant. The code comment in `config/settings.py` (#636) and every existing entry use `PLATFORM_TENANT`, and the deployment namespace `labs` is irrelevant to WorkItems. The proposal proceeds with `mctl`.
- mctl-glovo drift: agents `SERVICES` has `mctl-glovo`, but the mctl-api enum (as shown in this run's MCP tool schemas) and the gitops `SHEPHERD_FIX_ONLY_SERVICES` do not. A first-run drift check fails on it. The proposal records it in an explicit, reviewed allowlist of known drift with an issue link, rather than silently adding it to mctl-api. Should it instead be added to mctl-api or removed from agents?
- Where the cross-repo comparison runs: in mctl-agents CI, which fetches `registry.go` from mctl-api and needs a token with read access, or in mctl-api CI, which fetches the agents export. The proposal puts the export and offline comparison in mctl-agents and asks mctl-api to own the live side. Confirm the owner against #1114.
- Shepherd ownership for mctl-rules: gitops `cwft-mctl-agents-shepherd.yaml` says every onboarded service is temporarily in `SHEPHERD_FIX_ONLY_SERVICES`. The proposal adds `mctl-rules` there in a coordinated gitops PR. Confirm that fix-only (no merge by the shepherd) is the intended merge policy for mctl-rules.
- GitHub App permissions (clone, write, review) for mctlhq/mctl-rules, repo visibility and the CI and review policy could not be observed from this run. They must be verified by an operator before the canary.
- Deployed state of the failed run could not be read: `mctl_get_dev_loop` and `mctl_get_repo_binding` were outside this run's scope. The exact historical exception is therefore unconfirmed.
