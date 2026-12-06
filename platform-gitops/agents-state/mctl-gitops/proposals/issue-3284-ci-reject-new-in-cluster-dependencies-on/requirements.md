# CI guard: reject new in-cluster dependencies on public MCTL hostnames

## Context

Issue mctlhq/mctl-gitops#3284 is part of the Edge Independence epic (mctlhq/.github#462). The root cause, found in #3144: a request from a pod to one of the cluster's own public hostnames (`api.mctl.ai`, `tg.mctl.ai`, `ops.mctl.ai`, ...) takes the path pod -> Cloudflare edge -> Hetzner LB -> Traefik -> pod. At peak hours Cloudflare can send that hop through distant data centers, which adds seconds of latency. #3279 is removing these "hairpin" calls, so each one either moves to an internal Service URL or gets a written reason to stay public. Without a guard, the next service or values change brings them back.

The owner decided GO on 2026-12-06, as an acceptance criterion of the epic. Their decision asks for a CI check in mctl-gitops that scans the rendered manifests for URLs on MCTL public domains (`mctl.ai`, `mctl.me`, `mctl.ru` and their subdomains) that point at workloads in this cluster. The scan covers every base-service tenant service, the bootstrap chart (including the inline Helm values of Argo CD Applications such as `admins-mctl-api` and `mctl-portal`), the tenant chart, raw infra-component manifests and the Argo Workflows templates. Matches are compared with a reviewed allowlist, `platform-gitops/governance/public-endpoint-dependencies.yaml`, in which every entry names the workload, the variable, the host, a class and a reason. A new match that is not on the allowlist fails CI.

## User stories

- AS a platform owner I WANT CI to fail when a change adds a new in-cluster call to a public MCTL hostname SO THAT the hairpins removed under #3279 cannot come back unnoticed.
- AS a service author I WANT a clear error naming the workload, the variable and the host, and the allowlist fields to fill in SO THAT I can either switch to the internal Service URL or record a justified exception.
- AS a reviewer I WANT every remaining public dependency listed in one file, with a class and a reason SO THAT the epic's "each remaining public dependency is listed, with a reason" criterion can be audited in one place.
- AS a maintainer of the check I WANT a selftest and a mutation fixture SO THAT a later change that quietly weakens the detector fails CI.

## Acceptance criteria (EARS)

- WHEN `validate-manifests.yml` runs on a pull request, a push to `main` or a merge group THE SYSTEM SHALL render the base-service chart for every `platform-gitops/services/*/*/values.yaml`, the bootstrap chart with `platform-gitops/bootstrap/values.yaml`, the tenant chart for every `platform-gitops/tenants/*/values.yaml` and the argocd chart. It SHALL then run `scripts/validate-public-endpoint-dependencies.py` over those renders plus the raw YAML under `platform-gitops/infra-components/` and `platform-gitops/argo-workflows/`.
- WHEN the check finds a string in a scanned field whose host is `mctl.ai`, `mctl.me`, `mctl.ru` or any subdomain of them THE SYSTEM SHALL record a match identified by (source, workload, variable, host). Scanned fields are container `env[].value`, `ConfigMap` `data`/`binaryData` values, `VMProbe`/`Probe` static targets, and the env-like keys and URL-valued leaves of an Argo CD Application's inline Helm values.
- IF a match has no allowlist entry with the same (source, workload, variable, host) THEN THE SYSTEM SHALL fail with a GitHub `::error::` annotation that names the source file, the workload, the variable and the host, and SHALL print a ready-to-fill allowlist stub.
- IF an allowlist entry has an empty or missing `reason`, a `class` outside the closed set (`oidc-issuer`, `oauth-audience`, `oauth-redirect`, `link-generation`, `outside-in-probe`, `pending-migration`), or a `pending-migration` entry without `tracked_by` THEN THE SYSTEM SHALL fail, whether or not the entry matches anything.
- IF an allowlist entry matches no current finding THEN THE SYSTEM SHALL fail with a "stale entry" error, so that the allowlist shrinks as #3279 migrates callers.
- IF an input cannot be read or parsed (render output missing, allowlist missing, inline Helm values not valid YAML) THEN THE SYSTEM SHALL exit with an error distinct from a violation, never with an empty finding set.
- WHEN a workload gains `https://api.mctl.ai` as a base URL (for example `env.MCTL_API_URL: https://api.mctl.ai` in a service's `values.yaml`) and no allowlist entry covers it THE SYSTEM SHALL fail.
- WHEN the check runs with `--selftest` THE SYSTEM SHALL prove both directions on fixtures under `tests/fixtures/public-endpoint-dependencies/`: a new `api.mctl.ai` base URL fails, the same URL with a valid entry passes, an entry without a reason fails, a stale entry fails, and an internal `*.svc.cluster.local` URL passes.
- WHILE `main` holds the complete allowlist THE SYSTEM SHALL pass the check on `main`.
- WHERE a host is an MCTL public hostname not served by this cluster THE SYSTEM SHALL still treat it as a match unless `externalHosts` in the allowlist lists it with a reason (fail closed).

## Out of scope

- URLs hard-coded in application source code. The follow-up is a grep step in the app repositories' CI (see Open questions).
- Migrating the existing callers to internal URLs. #3279 owns that, and #3282 owns the OIDC JWKS and introspection fetches.
- Shell script bodies, `args` and `command` of Argo Workflow templates (for example `curl https://api.mctl.ai` inside a CWFT script).
- Hostnames in comments, `catalog-info.yaml` (Backstage metadata, not deployed into pods), promtool rule tests (`*_test.yaml`), Ingress/IngressRoute host declarations and NetworkPolicy objects.
- Any change to Cloudflare, Traefik, DNS or the edge configuration.

## Open questions

- Shell scripts inside ClusterWorkflowTemplates (`cwft-mctl-agents-*.yaml` contain `mctl.ai` URLs) are in-cluster callers too, but the issue names only env, ConfigMaps and probe or monitor targets. This proposal scans their `env` only and leaves script bodies out. Should a later iteration add a text scan of `source:`/`args:`?
- Which MCTL hostnames are *not* served by this cluster? This proposal fails closed: every MCTL hostname counts as in-cluster unless `externalHosts` lists it with a reason. The issue's wording ("that point at workloads running in this cluster") would also allow deriving in-cluster hosts from rendered Ingresses only. That is weaker because an unknown host would pass.
- Charts sourced from other repositories at a pinned commit (for example mctl-api `helm/` at `ddb6f57e...`) are not rendered. Only their inline values in the Application are scanned. Defaults hard-coded in those charts' own `values.yaml` are invisible to this check, the same limitation as application code.
- The follow-up grep step for app repositories needs a tracking issue. The implementer should reference it in the runbook once it exists.
