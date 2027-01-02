# Argo CD internal API for mctl-api (M1)

Tracker: mctl-gitops#3327, parent #3279, epic mctlhq/.github#462, ADR 0005
(`docs/adr/0005-edge-independence.md`).

**This document is design only.** It changes no route, Service, Ingress,
NetworkPolicy, certificate or environment variable. Live `ARGOCD_URL` stays
`https://ops.mctl.ai` until a later migration proposal and an explicit GO.
Plaintext on `argocd-server:80` is not the design. The OIDC issuer stays
`https://auth.mctl.ai`. Origin mTLS is not weakened, and this design adds no
public entrypoint.

## Decision

Recorded 2026-12-11 on #3327, from the owner's choice, confirmed in the
project thread: **authenticated internal TLS** from mctl-api to Argo CD.

What that means here:

- A namespaced cert-manager CA signs one leaf.
- A TLS-only ClusterIP Service in `argocd` serves that leaf on port 8443.
- A NetworkPolicy admits one caller: the mctl-api pods, on that port only.
- The bearer token and Argo CD RBAC stay as they are.
- mctl-api does not fall back to `https://ops.mctl.ai` when the internal
  path fails.
- Rollback puts the public URL back and proves one real call on that host.

The decision chooses the transport. It does not approve building it, and it
does not approve pointing mctl-api at it. Those are later PRs, listed under
"Later PRs". The 2026-12-06 plaintext acceptance on #3279 covers targets that
are the mctl-api Service. It does not cover Argo CD, and this decision does
not extend it.

## What production does today

Read from git. No live Service, Ingress, log or Cloudflare query was read
for this document. A gap is marked "not observed", not "absent".

| fact | evidence |
| --- | --- |
| `ARGOCD_URL` | `https://ops.mctl.ai` at `platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml:114` (`fdd0a4ed9`) |
| Token delivery | `ARGOCD_TOKEN` from Vault `platform/mctl-api/argocd-token`, property `token`, at `platform-gitops/bootstrap/templates/mctl-platform/mctl-api-secrets.yaml:15-18` (`fdd0a4ed9`). The token value was not read. |
| Argo CD account | `accounts.mctl-api: apiKey` at `platform-gitops/argocd/values.yaml:53` |
| RBAC | `p, mctl-api, applications, get, */*, allow` and `p, mctl-api, projects, get, *, allow` at `platform-gitops/argocd/values.yaml:198-206`. Read only. |
| Server TLS | `server.insecure: true` at `platform-gitops/argocd/values.yaml:149`. The comment says TLS for `ops.mctl.ai` terminates at Traefik, and that flipping this needs the probes and the Ingress rewritten. |
| Who may reach the API pod | `platform-gitops/argocd/templates/networkpolicy.yaml`: default deny, then Traefik pods to `argocd-server:8080`, and `labs` plus `labs-argocd-mcp` to the same port. The header (measured 2026-10-12) lists mctl-api on the public URL. |
| Chart | `platform-gitops/argocd/Chart.yaml` depends on `argo-cd` `10.18.2`. The networkpolicy comment records Service port 80 forwarded to pod 8080. The live Service was **not observed**. |
| Prune | `argocd-self-managed` has `prune: false` at `platform-gitops/argocd/templates/argocd-self-managed.yaml:21`. |
| mctl-api egress | No egress NetworkPolicy on the `mctl-api` namespace (`platform-gitops/bootstrap/templates/mctl-platform/mctl-api-c2-control.yaml:21`). |
| Allowlist | `Application/admins-mctl-api` `values.env.ARGOCD_URL` is `pending-migration`, tracked by #3279, in `platform-gitops/governance/public-endpoint-dependencies.yaml`. This design does not edit that file. |

The audit row M1 in `docs/runbooks/in-cluster-service-discovery.md` keeps its
original pins (`mctl-api.yaml:113`, mctl-api `cmd/api/main.go:2138@654514096`).
Those pins are the 2026-12-06 audit. The lines above are a later read.

### Client, pinned to the running image

mctl-api image tag `4.189.0` is git `087b04cbc` (the same commit the
Application's chart `targetRevision` uses). At that commit:

- `cmd/api/main.go:2196` sets `ArgoCDURL` from `ARGOCD_URL`, and the code
  default is `https://ops.mctl.ai` when the variable is empty.
- `cmd/api/main.go:484` passes that string only to `argocd.NewClient`. No
  other use was found. It is a transport base, not an issuer, audience or
  link.
- `internal/argocd/client.go:68-75` builds an `http.Client` with a 15s
  timeout and no custom `Transport`. There is no `RootCAs`, no
  `InsecureSkipVerify` and no second base URL.
- `internal/argocd/client.go:344-351` sends one `GET`, `Accept:
  application/json`, and `Authorization: Bearer` when a token is set. It
  does not retry and it does not call another host.
- The GETs are `/api/v1/applications/{name}` (`client.go:93`),
  `/api/v1/applications` with a query (`client.go:147` and `:233`),
  `/api/v1/projects/{name}` (`syncwindows.go:76`) and
  `/api/v1/applications/{name}/syncwindows` (`syncwindows.go:120`).

The values comment still mentions `GET /api/v1/projects/{name}/syncwindows`.
The client does not call that path. It GETs the project object. The later
proxy allowlist follows the client, not that comment.

Go's default transport verifies the server certificate against the system
roots. An https URL with this private CA fails closed today. An `http://`
URL would be sent in clear, because the client does not check the scheme.
The later migration sets an `https://` URL explicitly. It does not delete
`ARGOCD_URL`: an empty value uses the public code default, which is a
fallback and is not acceptable.

The client is REST JSON over `net/http`. It is not the Argo CD gRPC client.
On an https URL the default transport may negotiate HTTP/2. That was not
probed against argocd-server. The proxy must accept the negotiation the
client actually uses. **Not observed** against the live server.

## Chosen scheme

Same shape as the ZITADEL internal endpoint
(`docs/runbooks/zitadel-internal-endpoint.md`, manifests under
`platform-gitops/infra-components/identity/zitadel/`): a namespaced CA, one
leaf, Envoy terminating TLS, file-watched SDS, no plaintext listener, no
admin listener, catch-all 404. The objects below are the contract for a
later PR. They are not in this branch. `platform-gitops/argocd/` is what
`argocd-self-managed` syncs, so a manifest added there would apply on the
next sync. This design stays in `docs/`.

### CA

In namespace `argocd`, copying the `auth-internal` chain:

- Issuer `argocd-internal-selfsigned` (`selfSigned`).
- Certificate `argocd-internal-ca` (`isCA: true`, secret `argocd-internal-ca`).
- Issuer `argocd-internal-ca` (CA issuer, `secretName: argocd-internal-ca`).
- Certificate `argocd-internal-tls` (secret `argocd-internal-tls`).

The only DNS SAN is `argocd-internal.argocd.svc.cluster.local`. No
ClusterIssuer: another namespace must not be able to ask this CA for a
certificate. The CA key stays in `argocd`. Callers receive `ca.crt` only.
Durations match `auth-internal` (CA ten years, leaf 2160h) unless the
endpoint PR records a reason to differ. Renewal of the leaf is SDS, not a
pod restart. A CA rotation still needs every caller that trusts `ca.crt` to
restart.

### Service and port

| field | value |
| --- | --- |
| Name | `argocd-internal` |
| Namespace | `argocd` |
| Type | ClusterIP |
| Port | `8443`, name `https`, targetPort `8443` |
| DNS | `argocd-internal.argocd.svc.cluster.local` |

No Ingress, no hostPort, no externalIPs, no LoadBalancer, no NodePort, no
public DNS name and no `*.mctl.ai` alias. The URL a later migration sets is
`https://argocd-internal.argocd.svc.cluster.local:8443`.

The proxy dials the existing `argocd-server` Service on port 80 (pod 8080,
plain HTTP). That hop is the same plain hop Traefik uses today. It is not a
new plaintext API for callers. Callers never get a route to port 80 or 8080.

There is no plaintext listener on the proxy. A client that speaks HTTP to
8443 fails the handshake.

### Proxy routes

Envoy, image pinned by digest in the endpoint PR (the digest is chosen
then; this design does not pick one). Path handling matches the ZITADEL
proxy: `normalize_path`, `merge_slashes`, and
`path_with_escaped_slashes_action: REJECT_REQUEST`.

Forward only when the method is `GET` and the path is one of:

- exact `/api/v1/applications`
- prefix `/api/v1/applications/`
- prefix `/api/v1/projects/`

The query string is preserved. Everything else, including `POST`
`/api/v1/applications/{name}/sync`, the UI, `/api/webhook`, session and
account routes, gRPC and `/metrics`, is a direct 404 from the proxy and is
not forwarded. A prefix of `/api/v1/applications` without the trailing slash
would also match a different path; the exact-plus-slash split is deliberate.

`Authorization` is forwarded unchanged. The proxy does not add a token and
does not strip one.

`Host` rewrite is **not chosen**. The endpoint PR's read-only probe (below)
compares a project GET on the public host with the same GET through the
proxy. The starting rewrite, to be kept only if that probe matches, is the
backend Service `argocd-server.argocd.svc.cluster.local:8080`. It is not
`ops.mctl.ai`. If the bodies differ, the endpoint PR stops and records the
difference. It does not point the client back at the public host to make
them match.

### NetworkPolicy

Added in the endpoint PR, next to the policies in
`platform-gitops/argocd/templates/networkpolicy.yaml`. Not added here.

`allow-argocd-internal-ingress` selects the proxy pods
(`app.kubernetes.io/name: argocd-internal`) and allows TCP `8443` only.

- The endpoint PR ships `from: []`. No namespace is admitted. This is the
  same starting point as `allow-auth-internal-ingress`.
- The migration PR adds one `from` element, and only then: namespace
  `kubernetes.io/metadata.name: mctl-api` AND pod
  `app.kubernetes.io/name: mctl-api`. Both selectors sit in that one
  element. A `namespaceSelector` alone is not used (#1818: it also matches
  hostNetwork pods).

Policies this design does not change:

- `default-deny-ingress`
- `allow-argocd-server-clients` (Traefik to 8080)
- `allow-argocd-mcp-to-server` (`labs-argocd-mcp` to 8080)
- `allow-argocd-same-namespace`
- `allow-argocd-metrics-scrape`
- any policy in `mctl-api` (there is no egress policy to extend)

`allow-argocd-same-namespace` selects every pod in `argocd` and allows
ingress from every pod in `argocd`. A proxy in that namespace inherits it,
as `argocd-server` already does. This design does not narrow that policy.
Cross-namespace ingress to 8443 stays denied until the migration adds the
one mctl-api peer. mctl-api is not given a rule to `argocd-server:8080`.

The label `app.kubernetes.io/name: mctl-api` is what gitops already selects
(`backstage-netpol.yaml:61`, `mctl-api.yaml:49`). The live pod label set was
**not observed**. The migration reads it before writing the peer and adds
`app.kubernetes.io/instance` as well if the pods carry it.

### Caller trust

trust-manager was not installed on 2026-12-06
(`docs/runbooks/zitadel-internal-endpoint.md`). This design did not re-check
the cluster. **Not observed** whether that is still true.

mctl-api 4.189.0 cannot add a CA to the Argo client alone. `SSL_CERT_FILE`
would replace the system roots for the whole process, and that process also
calls public https hosts. The recommended caller trust, for the mctl-api
change that has to land before the URL moves:

- A new env var, `ARGOCD_CA_FILE`, mounted from `ca.crt` only.
- Unset: the client keeps today's system roots, so `https://ops.mctl.ai`
  keeps working.
- Set: the Argo client's pool is the system pool plus that PEM. Other
  clients in the process are unchanged.
- The file is unreadable or not a certificate: the client fails closed.
- `InsecureSkipVerify` is not added.

That env var does not exist in 4.189.0. The mctl-api change is not filed
and not written here. A process-wide bundle that contains the public roots
plus this CA is the fallback only if that change is refused. It is not the
recommendation, because it is process-wide.

The token, the account and the RBAC lines do not change.

## Later PRs

None of these is this branch.

1. **mctl-api.** `ARGOCD_CA_FILE` as above, with a unit test: a server on a
   private CA succeeds when the file is set, fails when it is not, and the
   client still has no `InsecureSkipVerify`. The code default of
   `ARGOCD_URL` may stay for now. Deleting the gitops value must not become
   the rollback, because the default is the public URL. A fail-closed
   default is a separate follow-up, not a blocker for the transport.
2. **Endpoint, gitops.** CA, proxy, ClusterIP Service, NetworkPolicy with
   `from: []`. `ARGOCD_URL` stays `https://ops.mctl.ai`. Post-merge checks
   are the endpoint rows in the table below. `argocd-self-managed` has
   `prune: false` today; the endpoint PR re-reads that line before it
   describes rollback.
3. **Migration GO, its own proposal.** Adds the one NetworkPolicy peer,
   sets `ARGOCD_URL` to
   `https://argocd-internal.argocd.svc.cluster.local:8443`, mounts
   `ARGOCD_CA_FILE`, and removes only the `values.env.ARGOCD_URL` row from
   the public-endpoint allowlist. Other `https://ops.mctl.ai` rows (the
   Argo CD `url`, the notifications context, the UI, the webhook, the
   freshness workflow, the blackbox probe) are not this caller and stay.
   `labs-argocd-mcp` stays on its current in-cluster HTTP path. It is not a
   fallback for mctl-api.

Admit the peer before, or in the same change as, the URL. Do not add a
public fallback to cover a sync race. If mctl-api rolls first and the
policy is not there yet, the call fails visibly. That is the intended
failure.

`ARGOCD_URL` is inline env. If the chart renders it into the container, the
Deployment rolls on its own. If it does not, the migration bumps
`ROLLOUT_MARKER` in the same change. This design does not bump it.

## Tests

Not run for this design. No token is minted or printed. No pod is created.
Commands the endpoint and migration PRs run are read-only except where a row
says the cluster objects already exist.

| test | expectation |
| --- | --- |
| T2 named caller | After the migration GO, a pod with `app.kubernetes.io/name: mctl-api` in namespace `mctl-api` completes a TLS handshake to `argocd-internal.argocd.svc.cluster.local:8443` using `ca.crt`. |
| T2 unnamed pod | A pod in `mctl-api` without that label times out on 8443. |
| T2 other namespace | A pod outside `mctl-api` and outside `argocd` times out on 8443. Before the migration GO this includes the mctl-api pods, because `from` is empty. |
| T2 no direct API | From a mctl-api pod, `argocd-server.argocd.svc.cluster.local:80` and `:8080` time out. Traefik and `labs-argocd-mcp` still reach 8080. |
| T3 no token | `GET /api/v1/applications` with no token returns 401, the same code as `https://ops.mctl.ai`. |
| T3 bad token | A syntactically valid bogus token returns 401, the same code as the public host. |
| T3 verb outside RBAC | `POST /api/v1/applications/{name}/sync` is 404 from the proxy and does not appear as a sync on argocd-server. The account's RBAC would also deny it; the test shows the proxy refused it. |
| T3 other paths | UI, `/api/webhook`, `/api/v1/session` and a `..` or encoded-slash path are 404 from the proxy. |
| TLS peer | A client without `ca.crt` fails verification. A client that sets the server name to anything but `argocd-internal.argocd.svc.cluster.local` fails verification. `curl -k` is not a pass. |
| Roots kept | With `ARGOCD_CA_FILE` set, another https client in the same process still verifies a public certificate. The Argo client is the only one that received the extra CA. |
| T4 no fallback | With the proxy scaled to zero, or with the mctl-api peer removed, an mctl-api Argo read fails visibly. The Cloudflare count for `ops.mctl.ai` from cluster egress does not rise during that window. |
| Host probe | Before any caller is switched, one `GET /api/v1/projects/{name}` through the proxy matches the public response, or the endpoint PR stops. **Not observed** here. |

A 403 from a second, less-privileged Argo CD account was not run. This
design does not mint one. The sync POST above is the negative auth check
that does not need a new account.

## No public fallback

- The client calls one base URL. It has no retry to another host
  (`client.go:344-356` at `087b04cbc`).
- Gitops sets the internal https URL explicitly. It does not clear
  `ARGOCD_URL`.
- The code default `https://ops.mctl.ai` remains a footgun if the variable
  is empty. Rollback and failure both set a URL. They do not rely on the
  default.
- The proxy has no route to `ops.mctl.ai` and no second cluster.
- A failed internal call is a failed call. It is not retried on the public
  host by the client, by the proxy or by a gitops fallback value.

## Rollback

**This design PR.** Revert the merge commit. No cluster object was added.

**Endpoint PR.** Revert the git commit. Because `prune: false` is set today,
revert alone leaves the proxy, Service, CA objects and NetworkPolicy in the
cluster. Delete them by hand after the revert, including Secrets
`argocd-internal-ca` and `argocd-internal-tls` if cert-manager does not own
them. Confirm `prune` again at that time: if a later change has set it to
true, a hand delete fights self-heal and git revert is the rollback. No
caller is using the Service, so mctl-api does not change. The public
Ingress, `server.insecure`, origin mTLS and `https://auth.mctl.ai` stay.

**Migration GO.** Set `ARGOCD_URL` back to `https://ops.mctl.ai`. Remove the
mctl-api `from` peer (the empty policy may stay). Restart mctl-api if the
env change does not roll it (`ROLLOUT_MARKER`). Then prove all three:

- the env value is `https://ops.mctl.ai`;
- one real Argo read from mctl-api succeeds (the sync-windows read or an
  application status read);
- that call shows up on `ops.mctl.ai` for the cluster egress in the same
  window.

Do not roll back by deleting the public Ingress, by setting
`server.insecure: false`, or by opening 8443 on a public hostname.

## Telemetry

The migration takes its own window. The audit figure is not that window.

- **Historical, not a baseline.** `docs/runbooks/in-cluster-service-discovery.md`
  records about 81k `Go-http-client` requests to `ops.mctl.ai` from cluster
  egress in 2026-11-29 to 2026-12-06, all of them Argo CD API reads. The
  networkpolicy header records about 3.2k mctl-api calls over 72h on
  2026-10-12. The gap between those two figures was **not observed** again
  and is not explained here. Unattributed remainder stays unattributed.
- **Before the migration GO.** 24h of Cloudflare
  `httpRequestsAdaptiveGroups` for `ops.mctl.ai` from cluster egress, by
  user agent and path, plus argocd-server request rate by peer. Same method
  as section 5 of the discovery runbook.
- **After, 24h.** The `Go-http-client` count from cluster egress drops by
  the part the before window attributed to mctl-api. It is not assumed to
  fall to zero. argocd-server's total request rate stays in the same band
  and the mctl-api portion comes from the proxy pods. mctl-api Argo-call
  latency is compared only where a metric already exists. This design adds
  none.

Those queries are post-merge verification for the migration, run by the
lead, as in section 3 of the discovery runbook.

## What stays public

`ops.mctl.ai` stays for the UI, GitHub `/api/webhook`, the
`argocd-freshness` workflow, the blackbox probe of `/healthz`, and any
Argo CD `url` or notifications link. `server.insecure` stays `true`.
Traefik origin mTLS and the Cloudflare-origin allowlist on the public
Ingress stay. `oidc.config` `issuer: https://auth.mctl.ai` stays. None of
these are the mctl-api API base.

## Rejected

- **Plaintext to `argocd-server:80`.** The owner rejected it on 2026-12-11.
  The mctl-api plaintext decision of 2026-12-06 does not cover this target.
- **`server.insecure: false` on argocd-server.** That moves every client,
  the UI, the webhook, the probes and the Ingress backend. The values
  comment already defers it. It is a different change from M1.
- **A public name for the internal Service, or a CoreDNS rewrite of
  `ops.mctl.ai`.** ADR 0005 rejects a DNS override that would also force
  in-cluster clients through origin mTLS, and a new public name is a new
  entrypoint.
- **Weakening `TLSOption default`** so in-cluster clients can present no
  Cloudflare client certificate to Traefik.
- **Reusing `labs-argocd-mcp` as mctl-api's API.** Different token, extra
  RBAC (`logs`, `clusters`), and a labs workload in front of a platform
  control plane.
- **Repointing `ARGOCD_URL` in this PR.** There is no GO, the caller cannot
  trust the CA yet, and the Service does not exist.

## Left open

These are open because they were not measured, or because a later decision
still has to be made. This design does not fill them in.

- Live caller attribution (argocd-server logs and a fresh Cloudflare
  grouping). The 3.2k/72h figure and the 81k/week figure are not
  reconciled.
- Live `svc/argocd-server` ports, the Ingress backend scheme, and the live
  mctl-api pod labels.
- Whether argocd-server's JSON depends on `Host`. The proxy rewrite stays
  unconfirmed until the endpoint probe.
- Whether trust-manager is installed now, and whether #3282 later picks a
  bundle instead of a per-client pool. The recommendation above is a
  per-client pool. It is not installed.
- The mctl-api change for `ARGOCD_CA_FILE` is not filed.
- A 401/403 parity probe against the live Service and `https://ops.mctl.ai`
  was not run.
- Whether a later review wants the proxy excluded from
  `allow-argocd-same-namespace`. This design leaves that policy as it is.
- The agents proposal
  `platform-gitops/agents-state/mctl-gitops/proposals/issue-3327-spike-edge-argo-cd-internal-api-transpor/`
  is still `proposed`. This branch does not edit it and does not approve
  it. Approval is a separate decision. It is not permission to migrate.
