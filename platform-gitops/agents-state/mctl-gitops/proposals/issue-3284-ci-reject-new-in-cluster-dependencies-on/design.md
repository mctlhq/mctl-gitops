# Design: issue-3284-ci-reject-new-in-cluster-dependencies-on

## Current state

- `.github/workflows/validate-manifests.yml` is the required `validate` check, sharded into `validate-1..4` plus `zitadel-iac`, with `validate` as an aggregator. `tests/test_required_check_job_ids.py` pins that shape. `validate-2` already installs Helm v3.16.4 and runs "Render and validate per-service manifests", a loop of `helm template test platform-gitops/helm-charts/base-service -f "$values"` over `platform-gitops/services/*/*/values.yaml`. The bootstrap and argocd charts are rendered in "Render and validate bootstrap and argocd charts" (`helm template test platform-gitops/bootstrap -f platform-gitops/bootstrap/values.yaml`).
- The repo's convention for policy detectors is a Python script under `scripts/` that reads a render or the tree, has a `--selftest` mode ("a detector never seen to fire is not known to work"), and raises a `CheckError` for unreadable inputs that is distinct from a violation. Examples are `scripts/validate-tenant-networkpolicy-allowlist.py`, `scripts/validate-image-mirrors.py` and `scripts/validate-tenant-workflow-shared-writes.py`. The CI steps install `pyyaml` and run `--selftest` before the real check.
- Reviewed governance inventories live in `platform-gitops/governance/` (`agent-credential-delivery.yaml`, `control-plane-failure-paths.yaml`, `policy-checkpoint-coverage.yaml`). Each has a `schema:` key, a header comment naming its enforcing test and runbook, and a runbook in `docs/runbooks/`. No public-endpoint inventory exists today.
- Where public-hostname URLs live today (grep of `https?://...mctl.(ai|me|ru)`):
  - Tenant service values: `services/labs/mctl-telegram/values.yaml` (tg.mctl.ai x14, alice.mctl.ai, mcp.mctl.ai, tg-preview.mctl.ai), `services/labs/mctl-telegram-preview/values.yaml`, `services/labs/pa-server/values.yaml` (tg.mctl.ai, alice.mctl.ai), `services/admins/mctl-support/values.yaml` (`MCTL_API_URL: https://api.mctl.ai` is a real hairpin; `MCTL_AUTH_ISSUER: https://api.mctl.ai` and `SUPPORT_PUBLIC_URL: https://support.mctl.ai` are legitimate), `services/labs/seerrsense`, `services/labs/projects-mcp`, `services/labs/mctl-pairdesk`, `services/labs/pfeifenpatenschaft-backend`.
  - Bootstrap Applications with inline `helm.values: |` strings: `bootstrap/templates/mctl-platform/mctl-api.yaml` (`ARGOCD_URL: https://ops.mctl.ai`, `SELF_URL`, `BACKSTAGE_URL`, `SUPPORT_A2A_URL`, `ZITADEL_ISSUER`, `OAUTH_ALLOWED_REDIRECT_URIS`, `GLOVO_MCP_RESOURCE`). Its chart comes from `mctlhq/mctl-api.git` at a pinned SHA and is not rendered locally. `bootstrap/templates/mctl-platform/mctl-portal.yaml` has `VAULT_ADDR: "https://secrets.mctl.ai"`, `metadataUrl: https://auth.mctl.ai/.well-known/...` and `baseUrl: https://api.mctl.ai`. `mctl-glovo.yaml` and `observability/monitoring.yaml` have auth.mctl.ai. Twenty-one bootstrap templates carry inline values.
  - Raw infra manifests: `infra-components/observability/blackbox/vmprobes.yaml` (VMProbe static targets, which are outside-in probes on purpose) and `.../access-login-probe-script.yaml` (ConfigMap).
  - Argo Workflows templates: seven `cwft-mctl-agents-*.yaml` mention MCTL URLs, mostly in script bodies.
  - Non-dependencies that must not match: `catalog-info.yaml` links, `vm-rules/tests/*_test.yaml`, NetworkPolicy files, Ingress hosts, comments.
- `bootstrap/values.yaml` `reservedPlatformHosts` maps platform hostnames to owners (api.mctl.ai -> mctl-api, auth.mctl.ai -> zitadel, ...). `test-reserved-hosts-policy.sh` already enforces it. It is useful context for an entry's reason but is not required by this check.
- #3279 (open) inventories the live hairpins from Cloudflare data: ops, api, tg, alice, tg-preview, secrets and auth. Its amended acceptance says each remaining public dependency is listed in "the allowlist that #3284 enforces".

Deployed state checked:
- `mctl_get_service_config(admins, mctl-support)` -> base-service, host `support.mctl.ai`, tag 0.4.1. This matches the gitops values that hold `MCTL_API_URL: https://api.mctl.ai`.
- `mctl_list_services(labs)` -> complete=true, 27 services. Public hosts served in-cluster include tg.mctl.ai, tg-preview.mctl.ai, alice.mctl.ai, academy.mctl.ai, seerrsense.mctl.ai, projects.mctl.ai, rules.mctl.ai, argocd.mctl.ai and others, so these subdomains are in-cluster workloads and justify the fail-closed host model.
- `$MCTL_GITOPS_ROOT` = `/workdir/mctl-gitops/platform-gitops` is set. I used the clone's identical `platform-gitops/` tree for reading and did not diff the two.
- `gh issue view 3279` -> OPEN, amended 2026-12-06. Hairpins are not removed yet, so the initial allowlist must carry them as `pending-migration`.
- Not observed: Cloudflare traffic data and the bodies of the mctl-api chart at its pinned SHA (another repository). See Open questions in requirements.md.

## Proposed solution

### 1. Allowlist file `platform-gitops/governance/public-endpoint-dependencies.yaml`

```yaml
# Header: issue #3284, epic mctlhq/.github#462; enforced by
# scripts/validate-public-endpoint-dependencies.py in validate-manifests.yml;
# runbook docs/runbooks/public-endpoint-dependencies.md
schema: mctl-public-endpoint-dependencies/v1
domains: [mctl.ai, mctl.me, mctl.ru]          # suffix match, including apex
externalHosts: []                             # exact MCTL hosts NOT served here: {host, reason, owner}; exact match only, no `*` or leading-dot suffix
entries:
  - source: platform-gitops/services/admins/mctl-support/values.yaml
    workload: Deployment/mctl-support          # kind/name as rendered
    variable: containers.<container>.env.MCTL_AUTH_ISSUER   # scoped: <containers|initContainers>.<c>.{env.<NAME>|command[i]|args[i]} | templates.<t>.{script.source|<script|container>.{env.<NAME>|command[i]|args[i]}|<initContainers|sidecars|containerSet>.<c>.{env.<NAME>|command[i]|args[i]}} | configmap.<key> | probe.targets[i] | values.<dotted.path>
    destination: https://api.mctl.ai           # exact normalized URL (or host[:port] for a bare host)
    class: oidc-issuer
    owner: mctl-support
    evidence: mctl-support <file>:<line>       # the code that only compares it with `iss` (implementer fills in)
    reason: Issuer string compared against token iss; not a fetch target.
  - source: platform-gitops/services/admins/mctl-support/values.yaml
    workload: Deployment/mctl-support
    variable: containers.<container>.env.MCTL_API_URL
    destination: https://api.mctl.ai
    class: pending-migration
    owner: mctl-support
    tracked_by: mctlhq/mctl-gitops#3279
    reason: Service-to-service base URL; moves to the internal Service under #3279.
```

**Classes.** The set is closed:
- `oidc-issuer`, `oauth-audience` (OAuth audiences and resource URLs, which #3279 names as legitimate), `oauth-redirect`, `link-generation`, `outside-in-probe`;
- `pending-migration`, a caller still to move;
- `justified-exception`, a server-side fetch that stays public by decision. An example is an OIDC client whose library cannot separate the fetch URL from the issuer: #3282 condition 2.

**Required fields.**
- Every entry needs a non-blank `reason` and `owner`.
- `pending-migration` and `justified-exception` require `tracked_by`, so a temporary exception cannot pass as permanent.
- `oidc-issuer`, `oauth-audience` and `link-generation` require `evidence`: the code or chart line showing that the value is never fetched.
  - An issuer that is also the base of discovery, JWKS, token, introspection or userinfo fetches is a fetch. It is not an `oidc-issuer` entry. This is the case for most of #3279's O1-O15 rows: ZITADEL issuers used with `oidc.NewProvider` or similar.

**Destinations.**
- An entry covers exactly one normalized destination. Another path or port on the same host is a new finding and needs its own review.
- A `destination` that contains `*`, is a regex or is not a parseable URL or host is an invalid entry. A bare host, the apex included, is valid and means only that host, because matching is exact. The same holds for `externalHosts`.
- Root path: an empty path and a lone `/` normalize to no path. Other paths are kept exactly.

### 2. Detector `scripts/validate-public-endpoint-dependencies.py`

The detector follows the shape of `validate-tenant-networkpolicy-allowlist.py`: pyyaml, a `CheckError` for unreadable input, `--selftest`, exit 0/1/2.

- **Inputs.** `--render SOURCE=FILE` pairs, with one pair per rendered values file so that a finding can name the values file a human edits. It also takes `--raw DIR` (it globs `*.yaml`, skips `*_test.yaml` and `catalog-info.yaml`, and parses multi-doc YAML) and `--allowlist PATH`.
- **Extraction** (per document):
  - Pod templates. For Deployment, StatefulSet, DaemonSet, Job, CronJob and Argo Rollout, read `env[].value`, `command[]` and `args[]` of every container and initContainer; the variable is `<containers|initContainers>.<name>.env.<NAME>` (or `.command[i]`, `.args[i]`). For Workflow, WorkflowTemplate, ClusterWorkflowTemplate and CronWorkflow, read env, command and args of every template's `container`, `script`, `initContainers[]`, `sidecars[]` and `containerSet.containers[]`, plus `script.source`. Kubelet expansion applies to each of them, because each becomes a pod container. The variable is prefixed with `templates.<template>.` and, for the list fields, the container name: `templates.<t>.initContainers.<c>.env.<NAME>`, `templates.<t>.sidecars.<c>.args[i]`, `templates.<t>.containerSet.<c>.command[i]`. Scoping the variable stops one allowlisted call from covering a new call to the same destination in another container or template.
  - ConfigMap: each `data` value, and each `binaryData` value after base64 decoding (read as text, undecodable bytes replaced); the variable is `configmap.<key>`.
  - VMProbe/Probe: `spec.targets.staticConfig.targets[]`; the variable is `probe.targets[i]`.
  - Argo CD Application: parse each `spec.source(s)[].helm.values` (a string) and `valuesObject` as YAML, then walk the tree. Leaves under any map key named `env`, `extraEnv` or `envVars` are scanned like env values. Any other string leaf is scanned for URLs only. The variable is `values.<dotted.path>` and the workload is `Application/<name>`. This is what covers mctl-api and mctl-portal, whose charts are not rendered here.
- **Matching.**
  - **Expansion first.** Kubernetes `$(VAR)` references in env values, `command[]` and `args[]` are expanded from the same container's env *before* tokenizing, so `URL=$(BASE_URL)/v1` is tokenized as the expanded URL.
  - **Candidates.** A tokenizer finds candidates:
    - anything shaped like `<scheme>://...` for any scheme (`http`, `https`, `ws`, `wss`, `grpc`, ...);
    - a schemeless `//host/...`;
    - in env-like values, `command[]`/`args[]` and `script.source`, a bare `host[:port]` as well.
  - **Parsing.** Each candidate is parsed with `urllib.parse.urlsplit`. A bare `host[:port]` candidate (no scheme and no leading `//`) is prefixed with `//` first, otherwise `urlsplit` reads `api.mctl.ai:8443` as a scheme. A candidate that already starts with `//` is parsed as is; prefixing it again would give an empty netloc. The host goes through `.lower()`, `.rstrip('.')` and IDNA, the default port is elided and userinfo is dropped. Literal-reference candidates (below) take a separate path.
  - **Domain test.** A host matches when it equals a configured domain or ends with `.` plus a domain. The test runs on the parsed host, never on the raw string.
  - **Lists.** Comma- or space-separated lists (for example `OAUTH_ALLOWED_REDIRECT_URIS`) produce one finding per destination, de-duplicated per (source, workload, variable, destination).
  - **Unresolvable references.**
    - Expansion follows the kubelet. It applies to `env[].value`, `command[]` and `args[]`, in one pass. A reference resolves only to a variable defined earlier in the same container, and `$$(VAR)` is a literal.
    - **Literal-reference candidates.** The definition is in requirements.md ("Reference segments"):
      - a reference segment in the **host or port**, after userinfo is dropped: `$(...)`, or in `script.source` also `${...}` and `$NAME`;
      - or a host that fails IDNA, as a last guard so no candidate is dropped.
      A reference only in userinfo, the path, the query or the fragment does not make a candidate literal. `https://api.mctl.ai/v1/$(ID)` is an ordinary finding whose destination keeps `$(ID)` in the path, as any path is kept.
      On that path:
      - userinfo is dropped first;
      - host and port are split from the netloc text, without `.port`;
      - the scheme is lower-cased, and the host is lower-cased outside reference segments;
      - a trailing dot is removed, the default port elided, and query and fragment dropped;
      - IDNA is skipped;
      - the domain test runs on the host's labels;
      - a match is a finding with that candidate as destination.
    - **Allowlisting a literal reference.** Only an exact entry with `literal_reference: true` covers it. The entry validator parses the destination with the same literal parser, in the same mode as the detector: `${...}` and `$NAME` count as reference segments if and only if the entry's `variable` ends with `.script.source`. It accepts the entry only if the host or port contains a reference segment (or the host fails IDNA), the host's labels match a configured MCTL domain, and the string equals its normalized form. Paths and referenced ports are allowed; `https://evil.com/$(X)/mctl.ai` is rejected. Every other entry keeps strict URL and host validation.
    - **Independence.** Other candidates in the same value are handled independently.
- **Argo Workflows script text.** `script.source`, `script.command[]`, `script.args[]`, `container.command[]` and `container.args[]` of every template are tokenized the same way, so the M5 exit-handler curls are visible. Comment lines (`#` after optional whitespace) are skipped only in a `script.source` whose interpreter is a shell or Python, where `#` starts a comment. The interpreter is the basename of `script.command[0]`, or of `script.command[1]` when `[0]` is `env`, so `/bin/sh` and `/usr/bin/env python3` count. Any other interpreter is scanned in full (fail closed). Even for a shell or Python, a `#` line inside a string body is not a comment:
  - for a shell, lines between a heredoc opener (`<<WORD`, `<<-WORD`, quoted or not) and its terminator are scanned in full;
  - for Python, lines inside a triple-quoted string are scanned in full;
  - if the tracker finds no heredoc terminator or closing triple quote, the rest of the script is scanned in full (fail closed).
- **Escapes.** A `$$(VAR)` escape is not expanded. Its literal `$(VAR)` is not reported as an *unresolved reference* in diagnostics, but it is a reference segment, so it follows the literal path and never reaches IDNA.
- **Verdict:**
  - an unmatched finding is a violation, printed with a YAML stub;
  - an entry with no finding is stale;
  - an invalid entry (no reason, bad class, `pending-migration` without `tracked_by`) is a violation;
  - a host in `externalHosts` with a reason is exempt.
- **`--selftest`.** Runs against fixtures in `tests/fixtures/public-endpoint-dependencies/`: a minimal Deployment render, a ConfigMap, a VMProbe, an Application with inline values, and allowlists. It asserts every case in requirements.md, including the mutation case: add `MCTL_API_URL: https://api.mctl.ai` and it fails; add the entry and it passes.
- **`--print-baseline`.** Emits stubs for all current findings. The implementer uses it once to build the initial allowlist, then classifies each stub by hand. CI never uses it.

### 2a. Reconciliation (not CI)

CI sees configuration, not traffic. The PR that introduces the check carries a reconciliation table.
- Each line of #3279's Cloudflare attribution, and each M/O row, maps to the allowlist entry that covers it, or to a named blind spot with a tracking issue. The blind spots are:
  - application-code default or runtime fallback;
  - Secret, Vault or `envFrom` value;
  - default of an externally sourced chart;
  - an HTTP redirect that leads to a public host.
- The runbook keeps this table. The epic closes only after #3283's negative tests and #3279's post-migration telemetry agree with it.

### 3. CI wiring

Add a step in `validate-2` of `validate-manifests.yml`, after the per-service render. It renders:
- base-service per service, with release name `<tenant>-<service>` so workload names resemble production (the Argo CD app name);
- bootstrap with its values;
- argocd with `--namespace argocd`;
- the tenant chart for each `platform-gitops/tenants/*/values.yaml`.

It then runs `--selftest` followed by the real check, with `--raw platform-gitops/infra-components --raw platform-gitops/argo-workflows`. No new job, so `validate`'s `needs` and `tests/test_required_check_job_ids.py` stay unchanged and the check is required through the existing aggregator. It runs on `pull_request`, `push` to main and `merge_group`, like the other steps.

### 4. Runbook `docs/runbooks/public-endpoint-dependencies.md`

It covers:
- what the check sees and does not see;
- how to fix a failure (prefer `<DEP>_INTERNAL_URL=http://<svc>.<ns>.svc.cluster.local`, the #3279 convention);
- how to add an entry, with owner and evidence;
- the reconciliation table;
- the source-code and runtime-default follow-up.

That follow-up is filed as a required work item in `roadmap/epics/edge-independence.yaml` (mctlhq/.github). The owner signs it off before the epic closes.

Add one line in `CLAUDE.md`'s runbook list.

## Alternatives

1. **Raw grep over the tree.** Cheap, but it matches comments, `catalog-info.yaml`, promtool tests and Ingress hosts, so the allowlist fills with noise. It also cannot name the workload or variable the issue asks for, and it misses values injected by chart templates. Dropped.
2. **Derive the in-cluster host set from rendered Ingress/IngressRoute hosts and flag only those.** Closer to the issue's literal wording, but it fails open: a host routed through an IngressRoute this check does not parse, or served by another Application, would pass silently. The fail-closed domain match with an explicit `externalHosts` list is stricter and simpler. Dropped (recorded as an open question).
3. **Render the external charts too (mctl-api at its pinned SHA via `helm template` from git).** It would see chart defaults, but it needs network access and credentials for other repositories, and it couples this check to their layout. The inline values already carry the platform-specific URLs. Dropped for now.
4. **Admission policy in the cluster (VAP rejecting such env).** It would catch out-of-band changes, but rejecting at sync degrades `root-app` instead of failing a PR. It is also hard to express an allowlist with reasons in CEL. Dropped.

## Platform impact

- **No cluster change.** CI, one governance YAML, one script, fixtures and a runbook only. Argo CD ignores `platform-gitops/governance/` (it is not under any Application path; the same holds for the existing governance files).
- **Backward compatibility.** The initial allowlist baselines every current finding, so `main` stays green. Existing hairpins enter as `pending-migration` with `tracked_by: mctlhq/mctl-gitops#3279` (or `#3282` for the OIDC fetches). The stale-entry rule then forces #3279's PRs to delete their entries as callers migrate.
- **CI cost.** Roughly 40 extra `helm template` runs (services render a second time, plus the tenants) add about 30 to 60 s to `validate-2`. To avoid that, the step can reuse a render directory produced once in the same job.
- **Risks:**
  - False positives on non-dependency strings in env, such as a `SUPPORT_PUBLIC_URL` used for link generation. Mitigation: these are the expected allowlist classes, and entries are cheap to add.
  - False negatives: application code and runtime fallbacks, external chart defaults, Secret-delivered URLs and HTTP redirects. Mitigation: they are named blind spots in the reconciliation table, each with a tracking issue. The source-code follow-up is a required epic item, and #3279's telemetry and #3283's negative tests close the loop at runtime.
  - Entry churn when a workload is renamed. Mitigation: the stale-entry error names the old key and the violation prints the new stub.
  - The bootstrap Application values are a YAML string inside YAML. If one fails to parse, the check raises `CheckError` and fails rather than skipping.
