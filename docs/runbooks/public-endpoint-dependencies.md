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
`reason`. A destination with a `$(VAR)`, an Argo or Helm `{{ ... }}`
expression (or, in `script.source`, `${VAR}` / `$VAR`) in its host or port
needs `literal_reference: true` and the exact literal text. An entry that matches no finding is stale and fails CI: delete it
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

## Reconciliation with #3279 (task 8)

Rows: M1 to M22 and O1 to O15 of #3279's static inventory (issue comment of
2026-12-06; the M rows are also in `docs/runbooks/in-cluster-service-discovery.md`,
section 5), then every line of the Cloudflare traffic attribution in the same
runbook. Each row maps to the allowlist entries that cover it (workload and
variable; every entry is `pending-migration` with `tracked_by:
mctlhq/mctl-gitops#3279` unless noted) or to a numbered blind spot above with
its tracking issue. A migration PR removes its own entries and updates its row.

**CI alone does not prove there is no runtime egress to public hostnames.**
The rows mapped to a blind spot are invisible to this check by construction,
and a mapped entry only proves the configuration, not the traffic. The
runtime check is #3279's post-migration telemetry (the Cloudflare
cluster-egress attribution below, re-run after each wave) and #3283's
negative tests with public egress blocked.

### M rows (runtime requests)

| row | caller -> host | coverage | tracking |
| --- | --- | --- | --- |
| M1 | mctl-api Argo CD client -> ops | `Application/admins-mctl-api` `values.env.ARGOCD_URL` | #3279 (owner decision) |
| M2 | mctl-agents Temporal workers -> api | blind spot 1: default in mctl-agents `orchestrator/temporal/mctl_client.py` | mctlhq/.github#465, #3279 (code-first) |
| M3 | mctl-agents Argo pods -> api | blind spot 1: `MCTL_API_BASE_URL` deliberately unset in `wft-lifecycle-bootstrap.yaml`, code default as M2 | mctlhq/.github#465, #3279 (code-first) |
| M4 | mctl-agents usage collector -> api | `ClusterWorkflowTemplate/mctl-agents-usage-collector` `templates.collect-usage.container.env.MCTL_API_BASE_URL` | #3279 (code-first) |
| M5 | Argo exit-handler `curl` -> api incidents | `ClusterWorkflowTemplate/mctl-agents-{implement,investigate,run,shepherd}` `templates.notify-telegram.script.source`, destinations `/api/v1/incidents` and `/api/v1/incidents/resolve-by-fingerprint` (8 entries) | #3308 (PR A) |
| M6 | Claude Agent SDK sessions -> api `/mcp` | blind spot 1: constant in mctl-agents `config/settings.py` | mctlhq/.github#465, #3279 (code-first) |
| M7 | mctl-telegram work context, assistant registry -> api | blind spot 1: `workContext.apiBaseUrl: ""` in `services/labs/mctl-telegram/values.yaml`, so mctl-telegram's code default applies | #3310 (PR F), mctlhq/.github#465 |
| M8 | mctl-telegram-preview -> api | blind spot 1: as M7, in `services/labs/mctl-telegram-preview/values.yaml` | #3310 (PR F), mctlhq/.github#465 |
| M9 | mctl-glovo C2 server JWKS -> api | blind spot 1: constant in mctl-glovo `internal/config/config.go` | mctlhq/.github#465, #3279 (code-first) |
| M10 | ZITADEL Actions v2 targets -> api webhooks | blind spot 5: `helm-charts/zitadel-iac/iac/customers.tf` | #3279 (own PR, later) |
| M11 | mctl-api support A2A client -> support | `Application/admins-mctl-api` `values.env.SUPPORT_A2A_URL` | #3279 (owner decision) |
| M12 | mctl-support REST and MCP clients -> api | `Deployment/admins-mctl-support-base-service` `containers.base-service.env.MCTL_API_URL` (`MCTL_AUTH_ISSUER` is an identifier: reclassify, do not migrate) | #3309 (PR E) |
| M13 | Backstage Vault client -> secrets | blind spot 2: `VAULT_ADDR` is a literal in the target template of ExternalSecret `backstage-oauth` (`bootstrap/templates/mctl-platform/mctl-portal.yaml`), which lands in Secret `backstage-secrets` | #3279 (owner decision) |
| M14 | coolify-mcp Vault client -> secrets | `Deployment/labs-coolify-mcp-base-service` `containers.base-service.env.VAULT_ADDR` | #3279 (owner decision) |
| M15 | Backstage work items, tenant backend, sign-in resolution -> api | `Application/admins-mctl-portal` `values.backstage.appConfig.workItems.baseUrl` | #3311 (PR C1) |
| M16 | Backstage custom-domains plugin -> api | blind spot 1: `customDomains.baseUrl` unset, plugin default | #3311 (PR C1) |
| M17 | Backstage scaffolder Argo Workflows module -> workflows | `Application/admins-mctl-portal` `values.backstage.appConfig.argoWorkflows.baseUrl` | #3279 (owner decision) |
| M18 | mctl-getmatch feed poller -> tg `/mcp` | blind spot 1: `TG_MCP_URL` unset, mctl-getmatch `src/config.ts` default | mctlhq/.github#465, #3279 (owner decision) |
| M19 | pa-server -> tg token, revoke, MCP | `Deployment/labs-pa-server-base-service` `containers.base-service.env.PA_SERVER_TG_*` (7 entries) | #3279 (owner decision) |
| M20 | pa-server -> alice | `Deployment/labs-pa-server-base-service` `containers.base-service.env.PA_SERVER_ALICE_*` (7 entries) | #3279 (owner decision) |
| M21 | mctl-telegram-preview PA -> tg-preview | `Deployment/labs-mctl-telegram-preview-base-service` `containers.base-service.env.PA_SERVER_TG_*` (7 entries) | #3279 (owner decision) |
| M22 | mctl-telegram-preview PA -> alice | `Deployment/labs-mctl-telegram-preview-base-service` `containers.base-service.env.PA_SERVER_ALICE_*` (7 entries) | #3279 (owner decision) |

The `PA_SERVER_TG_*` and `PA_SERVER_ALICE_*` entries of
`Deployment/labs-mctl-telegram-base-service` are the inert copies listed on
#3279 (`PA_ENABLED: "false"`); they go with M19 to M22.

### O rows (OIDC consumers of `auth.mctl.ai`, and O15)

These are #3282's scope. Their entries carry the baseline class
`pending-migration` with `tracked_by: #3279` until #3282 reclassifies or
moves them.

| row | consumer | coverage | tracking |
| --- | --- | --- | --- |
| O1 | argocd-server OIDC | `ConfigMap/argocd-cm` `configmap.oidc.config` (source `platform-gitops/argocd/values.yaml`) | #3282 |
| O2 | Argo Workflows server SSO | `Application/argo-workflows` `values.server.sso.issuer` | #3282 |
| O3 | Grafana generic OAuth (server side) | `Application/monitoring` `values.grafana.grafana.ini.auth.generic_oauth.token_url` and `.api_url` (`.auth_url` is browser-facing) | #3282 (C5) |
| O4 | Forgejo OIDC discovery | `Application/forgejo` `values.gitea.oauth.MCTL.autoDiscoverUrl` | #3282 |
| O5 | Vault OIDC auth | blind spot 5: `helm-charts/vault-human-auth-iac/iac/oidc.tf` | #3282 |
| O6 | Backstage auth providers | `Application/admins-mctl-portal` `values.backstage.appConfig.auth.providers.{oidc,zitadel-customer,zitadel-customer-google}.production.metadataUrl` | #3282 |
| O7 | Backstage oidc-provider ZITADEL upstream | `Application/admins-mctl-portal` `values.backstage.appConfig.oidcProvider.zitadel.issuer` | #3282 |
| O8 | mctl-api federation verifier, OAuth upstream | blind spots 2 and 5: `zitadel-iac/iac/mctl-api.tf` writes `MCTL_OIDC_PROVIDERS` into a Secret read through `envFrom` | #3282 |
| O9 | mctl-api sidecar `c2-control-token-refresher` | `Application/admins-mctl-api` `values.extraContainers.c2-control-token-refresher.env.ZITADEL_ISSUER.value` | #3282 |
| O10 | mctl-glovo sidecar `consent-token-refresher` | `Deployment/mctl-glovo` `containers.consent-token-refresher.env.ZITADEL_ISSUER` | #3282 |
| O11 | mctl-glovo C2 control verifier | `Deployment/mctl-glovo` `containers.server.env.GLOVO_C2_CONTROL_ISSUER` and `GLOVO_C2_CONTROL_JWKS_URL` | #3282 (C1) |
| O12 | mctl-academy | blind spots 2 and 5: `zitadel-iac/iac/labs-apps.tf` writes `ZITADEL_ISSUER` into a Secret | #3282 |
| O13 | coolify-mcp | blind spots 2 and 5: same Secret as O12 | #3282 |
| O14 | kube-apiserver (k3s control plane) | blind spot 5: `--oidc-issuer-url` in `infrastructure/k3s-preview/kube.tf` | #3282 |
| O15 | mctl-rules -> Backstage oidc-provider on app | `Deployment/labs-mctl-rules-base-service` `containers.base-service.env.OIDC_ISSUER` | #3282 or #3279 (owner to assign) |

### Cloudflare traffic attribution (cluster egress, 2026-11-29 to 2026-12-06)

| traffic | rows | coverage |
| --- | --- | --- |
| `tg.mctl.ai` `ChatGPT-User`, `Perplexity-User`, `Claude-User` | mctl-telegram canary, login-path edge check | `CronJob/labs-mctl-telegram-canary` `containers.canary.env.CANARY_BASE_URL`; an outside-in probe that is not migrating; its baseline entry is still `pending-migration` and is to be reclassified `outside-in-probe` |
| `tg.mctl.ai` `node` | M18 | blind spot 1 |
| `api.mctl.ai` `claude-code` | M6 | blind spot 1 |
| `api.mctl.ai` `curl` | M5 | M5 entries; the unexplained remainder (U3 on #3279) is empty in this window |
| `ops.mctl.ai` `Go-http-client` | M1 | M1 entry |
| `api.mctl.ai` `Python-urllib` | M2, M3 | blind spot 1 |
| `api.mctl.ai` `python-httpx` | M2 to M4 (the #3279 comment also names M12) | blind spot 1 (M2, M3); M4 and M12 entries |
| `api.mctl.ai` `Go-http-client` | M7/M8, M10, M9 (M9 inferred) | blind spot 1 (M7, M8, M9); blind spot 5 (M10) |
| `tg.mctl.ai` `Go-http-client` | canary discovery check; M19 | canary entry as above; M19 entries |
| `tg-preview.mctl.ai`, `alice.mctl.ai` `Go-http-client` | M21; M20, M22 | M20 to M22 entries |
| `secrets.mctl.ai` `node` | M14 (only the `coolify-mcp-users` mount) | M14 entry; M13 is not seen in this window |
| `auth.mctl.ai` `Go-http-client` | O1 to O5, O8 to O11, O14 (not attributable to one workload) | O rows above (#3282) |

### Cases the rendered configuration cannot show (#3284 T13)

| case | blind spot | runtime proof and owner |
| --- | --- | --- |
| Hard-coded runtime fallback: an app whose env var is empty falls back to a public MCTL URL | 1 | mctlhq/.github#465 (source-code follow-up). Its test: such an app makes its CI step fail. |
| HTTP redirect from an internal URL to a public MCTL host | 4 | #3283: its contained negative test, with public egress blocked, includes a caller whose internal URL answers with a redirect to a public MCTL host, and shows that the call fails rather than leaving the cluster. |
| Redirect URIs registered with the IdP (configuration) | none | In this check, class `oauth-redirect` (T6). |

The epic closes only after #3283's negative tests and #3279's post-migration
telemetry agree with this table.

## Follow-up: source code and runtime defaults

Application-source URLs, empty-env fallbacks and externally sourced chart
defaults are a required work item of `roadmap/epics/edge-independence.yaml`
(PR to mctlhq/.github). Its test: an app whose env var is empty falls back to a
public MCTL URL and its CI step fails. The owner signs it off before the epic
closes. Tracking issue: mctlhq/.github#465.

## Rollback

CI-only. Revert the PR, or remove the single step from `validate-2` if the
check misbehaves; the allowlist file may stay as documentation.
