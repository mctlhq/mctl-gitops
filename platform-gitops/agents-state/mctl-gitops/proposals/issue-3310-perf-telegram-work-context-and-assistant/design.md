# Design: issue-3310-perf-telegram-work-context-and-assistant

## Current state

Read at mctl-gitops `0053444` (the issue pins `e69677c28`; the cited lines are
unchanged).

- `platform-gitops/services/labs/mctl-telegram/values.yaml:575-581` and
  `platform-gitops/services/labs/mctl-telegram-preview/values.yaml:468-474`:
  `workContext` is `enabled: true`, `featureEnabled: true`, `tenant: mctl`,
  token from Vault `platform/mctl-api/surface-tokens` / `telegram-token`, and
  `apiBaseUrl: ""`.
- `platform-gitops/helm-charts/base-service/values.yaml:299-306` documents that
  `MCTL_API_BASE_URL` is rendered only while `apiBaseUrl` is non-empty.
  `templates/_helpers.tpl:185-188` implements it: `{{- if $wc.apiBaseUrl }}`,
  then emits `- name: MCTL_API_BASE_URL` unless the service's own `env` or
  `envValueFrom` already sets the key. Neither telegram values file sets it in
  `env`.
- With the variable absent, mctl-telegram (`51d980908`,
  `internal/config/config.go:880`, `envOr` at `:1301`) uses
  `https://api.mctl.ai`. Clients: work context (`cmd/server/main.go:338`,
  `internal/workctx/humaninput.go:199`) and assistant registry
  (`cmd/server/main.go:663`, `internal/assistantregistry/client.go:90`). These
  code references come from the issue and the runbook; the mctl-telegram repo is
  not in this clone.
- Pod labels: `base-service/templates/_helpers.tpl:37-38` sets
  `app.kubernetes.io/name: {{ include "base-service.name" . }}` and
  `app.kubernetes.io/instance: {{ .Release.Name }}`, which yields
  `base-service` and `labs-mctl-telegram` / `labs-mctl-telegram-preview`.
- `platform-gitops/bootstrap/templates/mctl-platform/mctl-api-netpol.yaml`:
  `allow-mctl-api-ingress` in namespace `mctl-api`, `podSelector: {}`, a single
  `ingress` element with one `from` list (own namespace, `traefik`,
  `kube-system`, `monitoring`, `argo-workflows`, the `mctl-glovo` server pod,
  `admins`) and no `ports`. `labs` is not admitted, so today an internal call
  from the telegram pods would be dropped.
- Egress from `labs`: `platform-gitops/helm-charts/tenant/templates/networkpolicy.yaml:55-100`
  renders `allow-cluster-egress` (when `networking.allowClusterEgress`) with
  `ipBlock 10.0.0.0/8` minus the node subnets, plus DNS to `kube-system`.
  `$MCTL_GITOPS_ROOT/tenants/labs/values.yaml:116-119` sets
  `allowClusterEgress: true`. Pod and Service CIDRs are inside 10.0.0.0/8, so
  no egress change is needed.
- The Service URL `http://mctl-api.mctl-api.svc.cluster.local:8080` is already
  used in-cluster: `argo-workflows/config/mctl-platform-config.yaml:34`,
  `cluster-templates/cwft-global-workflow-completion-hook.yaml:98`.
- Runbook `docs/runbooks/in-cluster-service-discovery.md`: rows M7/M8
  (lines 209-210) are "migrate in PR F"; preconditions table (lines 108-120):
  Traefik already reaches mctl-api over plain HTTP on 8080, `labs` enforces PSA
  `restricted` (no `hostNetwork`), new rules must be narrow and not copy the
  namespace-wide shape.
- `platform-gitops/governance/` contains only `agent-credential-delivery.yaml`,
  `control-plane-failure-paths.yaml` and `policy-checkpoint-coverage.yaml`;
  `public-endpoint-dependencies.yaml` (#3305) is not on `main`.

Deployed state checked:
- `mctl_get_service_status(labs, mctl-telegram)`: Argo app `labs-mctl-telegram`
  Synced/Healthy, destination namespace `labs`, image `0.162.8`, host
  `tg.mctl.ai`, port 8080, component `base-service`. Confirms the release name
  `labs-mctl-telegram` used in the selector.
- `$MCTL_GITOPS_ROOT/tenants/labs/values.yaml`: `allowClusterEgress: true`,
  `allowInternetEgress: true`.
- Live pod labels and mctl-telegram-preview's live status were not read in this
  run; the issue reports them read on 2026-12-06. Recorded under Open questions
  in requirements.md; T1's render is the static check.

## Proposed solution

One PR in mctl-gitops, three files.

1. Values (both releases), replacing `apiBaseUrl: ""`:
   ```yaml
     # Internal transport only (#3279 PR F, runbook rows M7/M8): the work-context
     # poll and the assistant registry reach mctl-api through its Service, not
     # api.mctl.ai. The surface:telegram token is unchanged. Keep this set: an
     # empty value omits MCTL_API_BASE_URL and mctl-telegram falls back to its
     # public default https://api.mctl.ai.
     apiBaseUrl: http://mctl-api.mctl-api.svc.cluster.local:8080
   ```
   The chart's existing `_helpers.tpl:185-188` turns this into the env var; no
   chart change.

2. NetworkPolicy: append a second element to `spec.ingress` of
   `allow-mctl-api-ingress`, leaving `ingress[0]` untouched:
   ```yaml
       # mctl-telegram and its preview (labs) poll human input and fetch the
       # assistant catalog over the Service (#3279 PR F, M7/M8). Both pods
       # only, port 8080 only; a separate element so the port limit does not
       # apply to the rule above. pa-server has no mctl-api client and is not
       # admitted. This also exposes mctl-api /metrics to these two pods.
       - from:
           - namespaceSelector:
               matchLabels:
                 kubernetes.io/metadata.name: labs
             podSelector:
               matchLabels:
                 app.kubernetes.io/name: base-service
               matchExpressions:
                 - key: app.kubernetes.io/instance
                   operator: In
                   values: [labs-mctl-telegram, labs-mctl-telegram-preview]
         ports:
           - protocol: TCP
             port: 8080
   ```
   Namespace and pod selectors sit in the same peer (AND semantics). The canary
   CronJob pods do not carry these labels and stay excluded.

3. Allowlist: if `platform-gitops/governance/public-endpoint-dependencies.yaml`
   exists at PR time with M7/M8 entries, remove them; otherwise state in the PR
   that there are none (a code default is not a rendered manifest).

Transport is plaintext HTTP to the Service under the owner decision of
2026-12-06 (runbook section 2): the same token already crosses Traefik ->
mctl-api in plain HTTP, and `labs` forbids `hostNetwork`. Edge controls are
kept: the surface principal's limits key on the principal, and tenant and
principal come from the token, not from the host.

The PR body carries the runbook section 3 contract: evidence with pinned
references, including the T4 property that neither client builds another base
URL (`cmd/server/main.go:338,663`, `internal/workctx/humaninput.go:199`,
`internal/assistantregistry/client.go:90` at `51d980908`); edge controls;
transport; the `/metrics` exposure; and the post-merge checks the lead runs.

## Alternatives

- **Set `MCTL_API_BASE_URL` in each service's `env`.** Works (`env` wins on
  conflict), but splits work-context config across two keys and leaves
  `apiBaseUrl: ""` as a misleading value. Dropped.
- **Admit the whole `labs` namespace (the shape of the existing rule).** Simpler
  but the runbook's precondition forbids copying the namespace-wide, all-ports
  shape; it would admit pa-server, argocd-mcp and the canary. Dropped.
- **Add `labs` to the existing `from` list of `ingress[0]`.** Cannot carry a
  port restriction without restricting every existing peer. Dropped in favour
  of a separate element.
- **Change mctl-telegram's code default to the Service URL.** Would move config
  into code and affect non-cluster runs; out of scope for this gitops-only PR.

## Platform impact

- Migrations: none. ArgoCD syncs the two releases (rolling the pods to pick up
  the env var) and root-app syncs the NetworkPolicy. Sync the netpol first or
  together; if the pods roll before the netpol, polls time out until it lands.
  Both are in one commit, so the window is the root-app vs. app sync gap.
- Backward compatibility: no API, token or route change; responses are the same.
- Resources: about 25.9k fewer requests a week through Cloudflare and Traefik;
  no added pods.
- Risks and mitigations:
  - Wrong selector labels -> polls time out. Mitigation: T1 shows rendered pod
    labels; the lead's post-merge T2 checks reachability; revert is one commit.
  - Preview release name differs from `labs-mctl-telegram-preview` -> preview
    blocked only. Mitigation: same as above.
  - `/metrics` readable by two more pods: telemetry, already reachable from
    `argo-workflows`, `admins` and `monitoring`; named in the PR.
  - Plaintext in-cluster: accepted under the owner decision; precondition
    (no `hostNetwork` in `labs`) holds per the runbook.
  - A later edit empties `apiBaseUrl` -> silent return to public path. Mitigated
    by the comment; the code-level fail-closed guard is the mctl-telegram
    follow-up.
