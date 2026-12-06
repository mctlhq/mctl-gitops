# Public MCTL hostnames as in-cluster dependencies

Issue mctlhq/mctl-gitops#3284, epic mctlhq/.github#462 (Edge Independence).
Allowlist: `platform-gitops/governance/public-endpoint-dependencies.yaml`.
Check: `scripts/validate-public-endpoint-dependencies.py`, step "Public MCTL
hostnames are not in-cluster dependencies (#3284)" in job `validate-2` of
`.github/workflows/validate-manifests.yml`.

## Why

A pod that calls one of the cluster's own public hostnames (`api.mctl.ai`,
`tg.mctl.ai`, `ops.mctl.ai`, ...) goes pod -> Cloudflare edge -> Hetzner LB ->
Traefik -> pod. At peak hours Cloudflare can route that hop through distant
data centers and add seconds (mctl-gitops#3144). #3279 moves these callers to
internal Service URLs; this check stops new ones appearing.

## What the check sees

It renders every base-service tenant service (release `<tenant>-<service>`),
the bootstrap, argocd and tenant charts, and reads the raw YAML under
`platform-gitops/infra-components/` and `platform-gitops/argo-workflows/`.
It looks for URLs and bare hosts on `mctl.ai`, `mctl.me`, `mctl.ru` and their
subdomains (matched on the parsed host, never a substring) in:

- container `env[].value`, `command[]`, `args[]` (Kubernetes `$(VAR)`
  references are expanded like the kubelet does);
- Argo Workflows templates: the same fields of `container`, `script`,
  `initContainers`, `sidecars`, `containerSet`, plus `script.source`
  (comment lines are skipped only for shell and Python scripts);
- ConfigMap `data` and `binaryData`, VMProbe/Probe static targets;
- inline Helm values of Argo CD Applications (`helm.values`, `valuesObject`).

A finding is identified by (source, workload, variable, destination). The
destination is normalized (lower case, no trailing dot, default port and
userinfo dropped, query and fragment dropped, `/` root path dropped) and
compared exactly.

Exit codes: 0 pass, 1 violation (new finding, stale entry, invalid entry),
2 input error (unreadable render or allowlist, inline values that are not YAML).

## Blind spots

CI reads configuration, not traffic. It does not see:

1. URLs hard-coded in application code and fallbacks used when an env var is
   empty.
2. Values delivered by Secrets, Vault, ExternalSecrets or `envFrom`.
3. Defaults inside charts sourced from other repositories (for example the
   mctl-api chart at its pinned SHA); only the Application's inline values are
   scanned.
4. HTTP redirects from an internal URL to a public MCTL host.
5. In-repo charts other than `base-service`, `tenant`, `bootstrap` and
   `argocd`. The CI step renders only those four. The IaC Job charts
   `platform-gitops/helm-charts/zitadel-iac`, `grafana-iac` and
   `vault-human-auth-iac` (deployed by bootstrap Applications from
   `path: platform-gitops/helm-charts/...`) are never rendered, and the
   Terraform they run inside cluster Jobs (`iac/*.tf`) is not read. That
   Terraform names public MCTL URLs: the ZITADEL Actions targets on
   `api.mctl.ai` in `zitadel-iac/iac/customers.tf` (row M10 below), the
   `auth.mctl.ai` issuer in `c2-machine-users.tf` and
   `vault-human-auth-iac/iac/oidc.tf` (O5). Values it writes into Secrets
   also fall under blind spot 2. The same holds
   for Terraform outside `platform-gitops/`, such as the kube-apiserver flags
   in `infrastructure/k3s-preview/kube.tf`.

CI alone does not prove there is no runtime egress to public hostnames. The
runtime check is #3279's post-migration telemetry and #3283's negative tests
(public egress blocked). #3283 must include a caller whose internal URL
answers with a redirect to a public MCTL host and show that the call fails.
Blind spots 1 and 3 are covered by the source-code follow-up below
(mctlhq/.github#465).

## Fixing a failure

Prefer an internal URL: add `<DEP>_INTERNAL_URL=http://<svc>.<ns>.svc.cluster.local[:port]`
(the #3279 convention) and have the code use it. If the public URL must stay,
add an entry to the allowlist file:

```yaml
- source: platform-gitops/services/<team>/<svc>/values.yaml
  workload: Deployment/<rendered name>
  variable: containers.<container>.env.<NAME>
  destination: https://api.mctl.ai        # exact normalized URL or host
  class: pending-migration
  owner: <team or service>
  tracked_by: mctlhq/mctl-gitops#3279
  reason: <specific reason>
```

The failure message prints a ready stub. Classes:

| class | needs | meaning |
| --- | --- | --- |
| `pending-migration` | `tracked_by` | caller still to move (#3279) |
| `justified-exception` | `tracked_by` | server-side fetch that stays public by decision (for example #3282) |
| `oidc-issuer`, `oauth-audience`, `link-generation` | `evidence` | value is only an identifier or link; cite the code line showing it is never fetched |
| `oauth-redirect` | | redirect URI registered with the IdP, followed by a browser |
| `outside-in-probe` | | probe that measures the public edge on purpose |

An issuer that is also the base of discovery, JWKS, token, introspection or
userinfo fetches is a fetch, never `oidc-issuer`. Every entry needs `owner` and
`reason`. A destination with a `$(VAR)` (or, in `script.source`, `${VAR}` /
`$VAR`) in its host or port needs `literal_reference: true` and the exact
literal text. An entry that matches no finding is stale and fails CI: delete it
in the PR that moves the caller. Do not add entries to silence a real new
hairpin; use `pending-migration` with `tracked_by`. `externalHosts` lists exact
MCTL hosts that are not served by this cluster (`host`, `reason`, `owner`); no
wildcards.

The first allowlist was generated from `--print-baseline`. Its
`pending-migration` entries marked "Baseline" were not reviewed against
application code: owners reclassify them (internal URL, or a class with
evidence) under #3279.

## Local run

```bash
python3 scripts/validate-public-endpoint-dependencies.py --selftest
# render as in the CI step, then:
python3 scripts/validate-public-endpoint-dependencies.py --render SOURCE=FILE ... \
  --raw platform-gitops/infra-components --raw platform-gitops/argo-workflows
python3 scripts/validate-public-endpoint-dependencies.py --print-baseline ...   # stubs, never used by CI
```

## Reconciliation with #3279

Each line of #3279's Cloudflare traffic attribution and each M/O row maps to
an allowlist entry or to a blind spot above. The table is completed in the
introducing PR from #3279's inventory; the epic closes only after #3283's
negative tests and #3279's post-migration telemetry agree with it.

| #3279 host | allowlist coverage |
| --- | --- |
| `api.mctl.ai` | `pending-migration` entries (env, Application values, Argo script text) |
| `ops.mctl.ai` | `pending-migration` entries (mctl-api `ARGOCD_URL`, ConfigMaps) |
| `tg.mctl.ai`, `tg-preview.mctl.ai`, `alice.mctl.ai` | entries under `services/labs/mctl-telegram`, `mctl-telegram-preview`, `pa-server` |
| `secrets.mctl.ai` | `VAULT_ADDR` entries |
| `auth.mctl.ai` | #3282 entries |
| hard-coded code defaults, Secret values, external chart defaults, redirects | blind spots 1-4 |

## Follow-up: source code and runtime defaults

Application-source URLs, empty-env fallbacks and externally sourced chart
defaults are a required work item of `roadmap/epics/edge-independence.yaml`
(PR to mctlhq/.github). Its test: an app whose env var is empty falls back to a
public MCTL URL and its CI step fails. The owner signs it off before the epic
closes. Tracking issue: mctlhq/.github#465.

## Rollback

CI-only. Revert the PR, or remove the single step from `validate-2` if the
check misbehaves; the allowlist file may stay as documentation.
