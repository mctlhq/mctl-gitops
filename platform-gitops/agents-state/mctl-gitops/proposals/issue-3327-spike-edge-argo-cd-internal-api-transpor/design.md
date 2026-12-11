# Design: issue-3327-spike-edge-argo-cd-internal-api-transpor

## Current state

**Caller config.** `platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml:113`
sets `ARGOCD_URL: https://ops.mctl.ai` in the env of the external mctl-api
chart. The chart is pinned to commit `ddb6f57e` and runs two replicas. The
token comes from `mctl-api-secrets` (`envFromSecret`). Its ExternalSecret
maps `ARGOCD_TOKEN` from Vault `platform/mctl-api/argocd-token`
(`mctl-api-secrets.yaml:15-17`). The client code is pinned in the audit
runbook as mctl-api `cmd/api/main.go:2138@654514096`.

**Argo CD server.** `platform-gitops/argocd/values.yaml`:
- `configs.params.server.insecure: true`: HTTP inside the cluster. The
  comment says TLS terminates at Traefik, and that turning it off needs the
  probes and the Ingress backend rewritten.
- `server.replicas: 2`, PDB `minAvailable: 1`.
- Ingress `ops.mctl.ai`, class traefik, cert-manager `letsencrypt-prod`.
- `accounts.mctl-api: apiKey`.
- RBAC `p, mctl-api, applications, get, */*, allow` and
  `p, mctl-api, projects, get, *, allow`. That is read only; projects are
  read for `mctl_get_sync_windows`.
- `global.networkPolicy.create: false`, so only the repo's own policies
  apply.

**Network.** `platform-gitops/argocd/templates/networkpolicy.yaml`:
- `default-deny-ingress` covers the namespace.
- `allow-argocd-server-clients` admits only the Traefik pods, on 8080.
- `allow-argocd-mcp-to-server` admits `labs` AND
  `app.kubernetes.io/instance: labs-argocd-mcp` on 8080. This is the
  precedent for a narrow in-cluster caller: it calls
  `http://argocd-server.argocd.svc` (Service 80 -> pod 8080) in plaintext.
- The header records the live callers as of 2026-10-12, including
  "mctl-api (ARGOCD_URL https://ops.mctl.ai, ~3.2k calls)" over 72h.

The `mctl-api` namespace has no egress policy
(`mctl-api-c2-control.yaml:21`). Its ingress policy `allow-mctl-api-ingress`
is in `mctl-api-netpol.yaml`. The mctl-api pods carry
`app.kubernetes.io/name: mctl-api`: `backstage-netpol.yaml:57-61` selects
them by that label in namespace `mctl-api`.

**Audit and decisions.** In `docs/runbooks/in-cluster-service-discovery.md`:
- Row M1 is "blocked: owner decision (Argo CD)".
- The `ops.mctl.ai` line says: "Argo CD RBAC ... also enforced by the
  service. Network: argocd-server admits only the Traefik pods and
  `labs-argocd-mcp` ... Blocked on the owner's transport decision."
- The section 2 preconditions record that Traefik speaks HTTP to
  argocd-server (80 -> 8080).
- Cloudflare 2026-11-29..12-06: `ops.mctl.ai` `Go-http-client` is about 81k,
  "Only Argo CD API reads (`/api/v1/applications[/...]`,
  `/api/v1/projects/...`)".
- Section 3 is the per-caller contract (evidence, edge controls, transport,
  T2/T3/T4, rollback, allowlist).

**Edge controls of `ops.mctl.ai`:**
- The Cloudflare custom rule `seerr` exempts AS24940 from SBFM/BIC for
  `ops.mctl.ai` (`infrastructure/cloudflare/zones/mctl-ai/firewall.tf:25`).
  That is an exemption, not a control.
- No rate limiting is deployed.
- `ops.mctl.ai` is not a Cloudflare Access application. `argocd` is, which
  is a different host.
- Traefik applies the Cloudflare-origin ipAllowList and origin mTLS on
  `websecure`.
- The blackbox VMProbe `platform-web` checks `https://ops.mctl.ai/healthz`
  (`infra-components/observability/blackbox/vmprobes.yaml:205`).

**Internal TLS precedent (#3282/#3302).**
`platform-gitops/infra-components/identity/zitadel/internal-ca.yaml` defines
a namespaced self-signed CA (no ClusterIssuer) that signs one leaf,
`auth-internal.zitadel.svc.cluster.local`.
`platform-gitops/infra-components/identity/zitadel/internal-proxy.yaml` runs
Envoy on 8443 with TLS only, a path allowlist and SDS cert reload. Its
ingress policy starts with an empty `from` list.
`docs/runbooks/zitadel-internal-endpoint.md` records two things:
- the owner's amendment on #3282: TLS with a verified peer for every caller,
  no plaintext and no disabled verification;
- that trust-manager is not installed, so CA distribution is still open.

Deployed state checked:
- `mctl_get_service_status(team=admins, service=mctl-api)` returned
  "ArgoCD application not found: admins-mctl-api". mctl-api is a bootstrap
  Application (`admins-mctl-api` in `bootstrap/templates/mctl-platform/`),
  not a catalogue service, so this tool does not resolve it. **Not
  observed.** It is not evidence of absence.
- `mctl_list_services(team=admins)` returned 8 catalogue services
  (`complete: true`). mctl-api and argocd-server are not among them, as
  expected for platform Applications. No live Service ports, pod labels or
  env of mctl-api or argocd-server were observed in this run.
- `$MCTL_GITOPS_ROOT` / `platform-gitops/services/` holds no mctl-api or
  argocd values (both are bootstrap-rendered). The gitops source read was
  the clone files cited above, at HEAD `956e981`.
- Live NetworkPolicies, the argocd-server access logs and Cloudflare
  analytics were not readable from this run. They are task 1 of the spike.

## Proposed solution

Deliver **one documentation PR**:
- a new `docs/runbooks/argocd-internal-api.md`;
- an M1 row and `ops.mctl.ai` line update in
  `docs/runbooks/in-cluster-service-discovery.md`;
- one pointer line under "Secrets Management" in `CLAUDE.md`, next to the
  in-cluster discovery pointer.

No manifest changes. The runbook has seven sections.

### 1. Evidence (read-only probes, results pinned with date and versions)

**E1 Caller attribution.** Three sources:
- argocd-server logs, 7 days, grouped by peer address and `grpc.method` /
  HTTP path (`kubectl -n argocd logs deploy/argocd-server`, or Loki if it is
  ingested);
- Cloudflare `httpRequestsAdaptiveGroups` for `ops.mctl.ai` from the
  cluster egress addresses, grouped by user agent and path, with the same
  method as section 5 of the discovery runbook;
- the mctl-api client code paths that build `/api/v1/applications` and
  `/api/v1/projects/{name}/syncwindows`, pinned `path:line@sha`.

The result is a table of caller, paths and weekly count. Any count not
matched to code is listed as unattributed. The result must explain the jump
from about 3.2k/72h (October) to about 81k/week, for example as new mctl-api
features or a polling loop.

**E2 Target.** Read live:
- `kubectl -n argocd get svc argocd-server -o yaml`: ports, `targetPort`,
  `appProtocol`;
- `kubectl -n argocd get ingress -o yaml`: backend port, and no
  `serversscheme` annotation.

**E3 Protocol and client behaviour.** From the mctl-api code, record:
- whether it uses REST/JSON over HTTP/1.1 (the Go-http-client UA and
  `/api/v1/...` paths suggest it does) or the Argo CD Go gRPC/gRPC-web
  client;
- the timeouts and retries;
- whether it ever tries a second base URL (it must not);
- whether it accepts a non-https `ARGOCD_URL`;
- whether it can add a CA bundle without dropping the system roots;
- the `Host` and `Authorization` handling.

Check whether argocd-server returns the same response on Service `Host`
(`argocd-server.argocd.svc.cluster.local`) as on `ops.mctl.ai`. `url:
https://ops.mctl.ai` in argocd-cm matters only for SSO redirects, not for
bearer API calls. Confirm this with the probe.

**E4 Token and RBAC.** Record the account, its capability (`apiKey` only, no
`login`), the RBAC lines, the token's Vault path and the rotation procedure.
Do not read or print the token. The probes in E5 use an unprivileged or
absent token only.

**E5 Network path and negative probes,** with no policy change:
- `kubectl -n argocd port-forward svc/argocd-server 18080:80`, then
  `curl -s -o /dev/null -w '%{http_code}'`:
  - on `/api/v1/applications` with no token: expect 401;
  - with a syntactically valid but bogus token: expect 401;
  - compare with the same calls on `https://ops.mctl.ai`.
- An ephemeral `kubectl run --rm` curl pod in `mctl-api` (and one in a
  tenant namespace, for example `labs` with a non-argocd-mcp label) calling
  `http://argocd-server.argocd.svc.cluster.local/healthz` must time out
  today, because only `default-deny-ingress` and Traefik / `labs-argocd-mcp`
  are admitted. This proves the baseline of T2.
- A 403 check (a token without rights) is recorded as "not run" unless a
  scoped test account already exists. The spike does not mint one.

### 2. Edge controls of `ops.mctl.ai` and how a direct path keeps them

The answers reuse the classes of section 4 of the discovery runbook:
- Cloudflare zone rules: not applicable or an exemption only.
- Traefik origin allowlist and mTLS: replaced by the NetworkPolicy.
- Argo CD RBAC and token: also enforced by the service.
- Path exposure: the Service serves every argocd-server route, including
  the UI, `/api/webhook`, gRPC and `/metrics` on 8083 (8083 is not on the
  Service 80 path).

Under option A, mctl-api could reach any route its token allows. That is the
same set it can reach on the public host, because the public Ingress does
not restrict paths either. This is recorded as "no change".

### 3. Transport comparison (for the owner)

| criterion | A: scoped plaintext to `argocd-server:80` | B: `argocd-internal` TLS proxy (Envoy) + namespaced CA | C: TLS on argocd-server (`server.insecure: false`) |
| --- | --- | --- | --- |
| Bytes on the pod network | Bearer token and app status in clear, caller node -> argocd-server node. The public path already carries them in clear on Traefik -> argocd-server (section 2 of the discovery runbook). | TLS caller -> proxy. The proxy -> argocd-server leg on 8080 stays plain, the same leg as Traefik -> argocd-server today. | TLS end to end. |
| Verified peer | No. | Yes: leaf `argocd-internal.argocd.svc.cluster.local`, CA trusted by mctl-api. | Yes, if mctl-api trusts the argocd CA. |
| Extra restriction | None beyond RBAC. | Path and verb allowlist: `GET /api/v1/applications*` and `GET /api/v1/projects/*`. This narrows the token's effective reach below its RBAC. | None beyond RBAC. |
| Consistency with owner precedent | Matches the mctl-api-target decision (2026-12-06). Does not match the #3282 amendment (TLS with verified peer). | Matches the #3282 amendment and reuses `internal-ca.yaml` / `internal-proxy.yaml`. | Matches #3282 in principle. |
| Changes outside mctl-gitops | Probably none: `ARGOCD_URL` repoint only, if E3 shows the client accepts http. | mctl-api must trust an extra CA (env or mounted bundle) without replacing the roots. Code-first if E3 shows it cannot. | As B, plus the Ingress, the probes and argocd-mcp must move to HTTPS backends. |
| Blast radius of a mistake | Low: one env var and one policy rule. | Medium: a new Deployment, CA and Certificate in `argocd`, synced by `argocd-self-managed` (`prune: false`). | High: every client of argocd-server, the UI and the webhook. The values comment explicitly defers it. |
| Ops cost | None. | One more Deployment (2 replicas, about 32Mi each), CA rotation runbook, cert renewal via SDS. | Cert renewal on argocd-server, Traefik serversTransport. |

**Recommendation for the owner: option B.** The Argo CD token is read-only
today, but it reads every Application's status, and argocd-server is a
cluster-admin-adjacent control plane. B gives the verified-peer property the
owner already required for ZITADEL (#3282). It also adds a verb/path
allowlist that A and C cannot provide. B reuses the CA and proxy pattern that
is already reviewed. Option A is acceptable only under a separate, explicit
owner decision that extends the 2026-12-06 plaintext threat model to Argo CD.
That decision must be recorded on #3279 with the same preconditions.
Option C is rejected for M1.

### 4. Access contract for the later migration

- Source: namespace `mctl-api` (`kubernetes.io/metadata.name: mctl-api`)
  AND pod `app.kubernetes.io/name: mctl-api`, in one `from` element. The
  live label set is confirmed by E2/E5; if the chart adds
  `app.kubernetes.io/instance`, include it.
- Target:
  - A: policy `allow-mctl-api-to-argocd-server` in
    `platform-gitops/argocd/templates/networkpolicy.yaml`, podSelector
    `app.kubernetes.io/name: argocd-server`, TCP 8080 only.
  - B: policy on the `argocd-internal` proxy pods, TCP 8443 only, plus one
    rule admitting the proxy pods to argocd-server 8080.
- No new rule in `mctl-api` (no egress policy there). If one is added
  later, it must name the same target.
- Config: `ARGOCD_URL` is repointed in place, because it is a transport-only
  base URL (convention in section 1 of the discovery runbook), with a
  comment marking it internal. Confirm in E3 that mctl-api uses it for
  nothing else, such as UI links. If it does, add a sibling
  `ARGOCD_INTERNAL_URL` code-first instead.

### 5. Tests the migration PR must carry

- **T2:**
  - mctl-api pod -> target connects;
  - an unlabelled pod in `mctl-api` is refused;
  - a `labs` pod that is not `labs-argocd-mcp` is refused;
  - for B, mctl-api -> `argocd-server:8080` directly is refused (only the
    proxy is admitted).
- **T3:**
  - 401 without a token and with an invalid one, identical to the public
    path;
  - 403 for a verb outside the RBAC, for example
    `POST /api/v1/applications/{app}/sync` with the mctl-api token, identical
    to the public path;
  - for B, the same request is refused by the proxy (403/404) before it
    reaches Argo CD.
- **T4:**
  - with the target scaled or blocked, an mctl-api call (for example
    `mctl_get_sync_windows`) fails visibly;
  - the Cloudflare count for `ops.mctl.ai` from cluster egress does not rise
    during the test.
- **TLS (B only):**
  - a client without the CA fails verification;
  - a wrong SAN fails;
  - mctl-api still reaches public https hosts (roots not replaced).

### 6. Rollback (for the migration)

Revert the PR, which restores `ARGOCD_URL: https://ops.mctl.ai`, and bump
`ROLLOUT_MARKER` if the env change does not roll the pods. Delete the added
NetworkPolicy and proxy objects by hand, because `argocd-self-managed` runs
with `prune: false` (see the rollback note in `networkpolicy.yaml`). Then
prove the rollback:
- the env shows the public URL;
- one `mctl_get_sync_windows` call succeeds;
- that call appears in the Cloudflare `ops.mctl.ai` count.

### 7. Telemetry

- **Before:** the 24h Cloudflare count for `ops.mctl.ai`, user agent
  `Go-http-client`, by path, from cluster egress, plus the argocd-server
  request rate by peer.
- **After (24h):** the Cloudflare count drops to the unattributed remainder
  from E1; the argocd-server request rate is unchanged in total and now
  comes from the mctl-api pod IPs (A) or the proxy (B).
- mctl-api Argo CD call latency, where exported, is compared before and
  after.
- These checks are "post-merge verification" run by the lead, per section 3
  of the discovery runbook.

## Alternatives

- **Write the migration directly (repoint `ARGOCD_URL` plus a policy).**
  Dropped: the issue and the discovery runbook both forbid it without an
  owner transport decision, and the caller attribution is not established.
- **Expose argocd-server through a cluster-internal Traefik entrypoint**
  (keep `ops.mctl.ai` but resolve it to Traefik's ClusterIP). Dropped: the
  #3282 amendment rules out a DNS override of public names. It also keeps
  Traefik on the path, and it needs origin-mTLS handling for in-cluster
  clients.
- **Reuse `labs/argocd-mcp` as the internal API for mctl-api.** Dropped: it
  is an MCP surface with a different token and RBAC (`logs`, `clusters`),
  and chaining one platform control plane through a labs tenant service
  inverts the trust direction.

## Platform impact

- **This PR:** documentation only. No migration, no runtime change and no
  resource impact.
- **Risk:** the probes could be mistaken for changes. Mitigation: every
  command is port-forward, a read-only `get`, or an ephemeral `--rm` pod;
  no token is minted or printed.
- **Risk:** the attribution stays incomplete. Mitigation: unattributed
  counts are recorded as such and the M1 after-state target accounts for
  them.
- **Later migration (not this PR):**
  - Option B adds one small Deployment, an Issuer and two Certificates in
    `argocd`.
  - It removes about 81k weekly requests from the Cloudflare path, along
    with their dependency on the edge.
  - `ops.mctl.ai` stays for UI, webhook, CI freshness and the blackbox probe.
