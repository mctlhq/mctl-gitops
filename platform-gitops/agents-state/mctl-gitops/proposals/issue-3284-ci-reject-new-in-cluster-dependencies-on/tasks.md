# Tasks: issue-3284-ci-reject-new-in-cluster-dependencies-on

- [ ] 1. Write `scripts/validate-public-endpoint-dependencies.py`.
  - **Sources.** It extracts findings from:
    - pod-template env, in workloads and Argo Workflows templates, after `$(VAR)` expansion;
    - ConfigMap data;
    - VMProbe/Probe static targets;
    - Argo CD Application inline Helm values (the `helm.values` string and `valuesObject`);
    - Argo Workflows `script.source`, `command` and `args`.
  - **Matching.** It parses and normalizes every candidate URL or host as described in the design, then matches the parsed host against the `mctl.ai`/`mctl.me`/`mctl.ru` suffixes.
  - **Comparison.** It compares the findings with the allowlist on (source, workload, variable, destination).
  - **Modes.** It needs a `CheckError` for unreadable input, plus the `--selftest` and `--print-baseline` modes.
  - **DoD.** Running it on local renders prints findings that name source, workload, variable and destination. Exit codes are 0 for pass, 1 for a violation and 2 for an input error.
- [ ] 2. Add fixtures under `tests/fixtures/public-endpoint-dependencies/` (Deployment render, ConfigMap, VMProbe, Application with inline values, and good, bad and stale allowlists) and wire them into `--selftest` (depends on 1). DoD: the selftest asserts every case in T1 to T6 and fails if any detector branch stops firing.
- [ ] 3. Create `platform-gitops/governance/public-endpoint-dependencies.yaml` (schema `mctl-public-endpoint-dependencies/v1`) from the `--print-baseline` output. Depends on 1.
  - **Classify** each entry by hand, using the closed class set.
    - `pending-migration` and `justified-exception` get `tracked_by` (mctlhq/mctl-gitops#3279, #3282 or the decision).
    - `oidc-issuer`, `oauth-audience` and `link-generation` get `evidence` that the value is never fetched.
    - An issuer that is also a fetch base is never `oidc-issuer`. Use #3279's O1-O15 rows, which record each library's behaviour.
  - Give each entry a specific `reason` and an `owner`, and its exact `destination`.
  - **DoD:**
    - the check passes on the branch;
    - no entry lacks a reason or an owner;
    - no destination is a wildcard or suffix;
    - every live hairpin host from #3279's inventory (ops, api, tg, alice, tg-preview, secrets, auth) that appears in env, values or script text is either `pending-migration` or has a class with a reason.
- [ ] 4. Add the step "Public MCTL hostnames are not in-cluster dependencies (#3284)" to job `validate-2` in `.github/workflows/validate-manifests.yml`. The step renders base-service per service (release `<tenant>-<service>`), bootstrap, argocd (`--namespace argocd`) and the tenant chart per tenant into a tmpdir, installs pyyaml, then runs `--selftest` and the check with `--raw platform-gitops/infra-components --raw platform-gitops/argo-workflows` (depends on 1 to 3). DoD: the step is green on the PR, no job ids change, and `tests/test_required_check_job_ids.py` and `tests/test_validate_aggregator.py` still pass.
- [ ] 5. Write `docs/runbooks/public-endpoint-dependencies.md`: scope and blind spots, how to fix a failure with an internal `<DEP>_INTERNAL_URL`, how to add an allowlist entry, and the app-repo grep follow-up. Add a pointer line to `CLAUDE.md`'s runbook list (depends on 3). DoD: the runbook is linked from the allowlist header and from `CLAUDE.md`.
- [ ] 6. Run the mutation proof both ways on the PR branch (depends on 4). Add `MCTL_API_URL: https://api.mctl.ai` to a service's env with no entry: the check fails. Revert: it passes. Record both CI run links in the PR description. DoD: the PR description links one red run and one green run.
- [ ] 7. Open a tracking issue for the source-code and runtime-default half. Depends on 5.
  - **Scope of the issue:**
    - a grep or parse step in the app repositories' CI for MCTL URLs in code;
    - a check of fallback defaults used when an env var is empty;
    - the defaults of externally sourced charts.
  - **Placement.** Add it as a required work item of `roadmap/epics/edge-independence.yaml` through a PR to mctlhq/.github, and reference it in the runbook.
  - **DoD:**
    - the issue exists and is a required epic item;
    - the runbook links it;
    - the PR description says the owner signs it off before the epic closes.
- [ ] 8. Write the reconciliation table into the PR description and the runbook. Depends on 3.
  - **Rows:** every line of #3279's Cloudflare traffic attribution and every M/O row.
  - Each row maps to the allowlist entry that covers it, or to a named blind spot with its tracking issue: code default, Secret value, external chart default or HTTP redirect.
  - **DoD:**
    - no row is left unmapped;
    - the table states that CI alone does not prove there is no runtime egress;
    - it names #3279's telemetry and #3283's negative tests as the runtime check.

## Tests

- [ ] T1. Mutation: a fixture Deployment gains `env MCTL_API_URL=https://api.mctl.ai` and the allowlist has no entry. The check fails and names `env.MCTL_API_URL` and `api.mctl.ai`.
- [ ] T2. The same fixture with a valid entry (class and reason) passes.
- [ ] T3. An allowlist entry without `reason`, with an unknown `class`, or a `pending-migration` entry without `tracked_by` each fails, even when it matches a finding.
- [ ] T4. A stale allowlist entry that matches no finding fails.
- [ ] T5. `http://mctl-api.admins.svc.cluster.local:8080` and a non-MCTL host such as `https://claude.ai/...` produce no finding. `https://foo.mctl.me` and the apex `https://mctl.ru` do.
- [ ] T6. An Application whose inline `helm.values` string contains `env: {SELF_URL: https://api.mctl.ai}` yields the finding `values.env.SELF_URL`. A comma-separated `OAUTH_ALLOWED_REDIRECT_URIS` yields one finding per MCTL host. Unparseable inline values give exit 2, not a pass.
- [ ] T7. Files named `catalog-info.yaml` and `*_test.yaml` under `--raw` are skipped, and comments containing MCTL URLs never match.
- [ ] T8. The real check on the repository tree is green on the PR (and therefore on `main` after merge).
- [ ] T9. Normalization.
  - Each of these produces one finding with the expected normalized destination, and one allowlist entry for that destination covers all of them:
    - `HTTPS://API.MCTL.AI/`
    - `https://api.mctl.ai./`
    - `https://api.mctl.ai:443/`
    - `https://user@api.mctl.ai/`
  - `https://api.mctl.ai:8443/` is a different destination, so it is a new finding.
  - `wss://tg.mctl.ai/ws`, `grpc://api.mctl.ai` and `//api.mctl.ai/x` are findings.
  - `https://api.mctl.ai.example.com` and `https://notmctl.ai` are not.
- [ ] T10. Env expansion.
  - A container with `HOST=api.mctl.ai` and `URL=https://$(HOST)/v1` yields a finding for `env.URL` with destination `https://api.mctl.ai/v1`.
  - An unresolvable `$(X)` in `https://$(X).mctl.ai` is a finding, not a pass.
- [ ] T11. Allowlist strictness. Each of these is rejected as an invalid entry:
  - an entry without `owner`;
  - an entry whose `destination` is `*.mctl.ai`, `mctl.ai` (standing for subdomains) or a regex;
  - an `externalHosts` item that is a suffix;
  - an `oidc-issuer` entry without `evidence`.
  - An entry for `https://api.mctl.ai/v1` does not cover a finding for `https://api.mctl.ai/v2`.
- [ ] T12. Script text.
  - A ClusterWorkflowTemplate whose `script.source` runs `curl -fsS https://api.mctl.ai/api/v1/x` yields a finding with variable `script`.
  - The same URL on a `#` comment line does not.
  - `args: ["--url=https://tg.mctl.ai"]` yields `args[0]`.

## Rollback

The change is CI-only and touches no cluster resource. To roll back, revert the PR: this removes the workflow step, the script, the fixtures, the governance file and the runbook. If only the check misbehaves (for example a false positive blocking an urgent change), a PR that removes the single step from `validate-2` restores the previous gate. The allowlist file can stay as documentation until the step is fixed. Do not edit the allowlist to silence a real new hairpin; add a `pending-migration` entry with `tracked_by` instead.
