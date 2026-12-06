# Design: issue-3282-feat-identity-route-server-side-oidc-cal

## Current state

### ZITADEL deployment and reachability

- `platform-gitops/bootstrap/templates/core-infra/zitadel.yaml`: ZITADEL
  v4.20.5 (chart 10.3.0) runs in the `zitadel` namespace. It is configured with
  `ExternalDomain: auth.mctl.ai`, `ExternalPort: 443`, `ExternalSecure: true`
  and `TLS.Enabled: false`, so the API Service speaks plain HTTP on 8080. The
  public Ingress routes `auth.mctl.ai` `/` to the API and `/ui/v2/login` to the
  Login V2 UI.
- `platform-gitops/infra-components/identity/zitadel/networkpolicy.yaml`:
  default-deny ingress. `allow-zitadel-http` admits :8080 only from the
  `traefik` namespace, the `monitoring` namespace (metrics scrape), the
  `zitadel-login` pods and the `zitadel-iac` Job. No application namespace can
  reach ZITADEL in-cluster today.
- **Precedent for the internal path:** `platform-gitops/helm-charts/zitadel-iac/iac/provider.tf`
  already calls `zitadel.zitadel.svc.cluster.local:8080` with
  `insecure = true` and `transport_headers = { "x-zitadel-instance-host" = "auth.mctl.ai" }`.
  Its comment records why: ZITADEL picks the instance from the host, and a
  request without that header resolves no instance (measured on v4.19.2). The
  JWT audience stays the public issuer `https://auth.mctl.ai`. This
  demonstrates condition 3 for one caller. It does not show what issuer
  ZITADEL prints in discovery or introspection responses on that path.
- `platform-gitops/infra-components/data/forgejo/networkpolicy.yaml`
  (`allow-forgejo-oidc-egress`) explains why callers go out today: Traefik's
  websecure entrypoint only admits Cloudflare addresses (origin allowlist +
  `TLSOption default` mTLS). An in-cluster client therefore cannot reach
  `auth.mctl.ai` through Traefik directly. ADR 0005 also rejects the CoreDNS
  rewrite for this reason.

### Server-side callers of auth.mctl.ai found in this repository

Found by grepping `platform-gitops/` for `auth.mctl.ai`, `ISSUER`, `jwks`,
`introspect`. #3279's design (`agents-state/mctl-gitops/proposals/issue-3279-.../design.md`,
line 59) explicitly hands these callers to #3282.

| # | Caller (file) | Config today | Server-side calls | Fetch URL separable from issuer in config? |
|---|---|---|---|---|
| C1 | mctl-glovo C2 control validator (`bootstrap/templates/mctl-platform/mctl-glovo.yaml:686-687`, enabled by `mctlGlovo.control: true` in `bootstrap/values.yaml`) | `GLOVO_C2_CONTROL_ISSUER=https://auth.mctl.ai`, `GLOVO_C2_CONTROL_JWKS_URL=https://auth.mctl.ai/oauth/v2/keys` | JWKS | **Yes**: two variables already |
| C2 | mctl-glovo `consent-token-refresher` (`mctl-glovo.yaml:788-811`) | `ZITADEL_ISSUER=https://auth.mctl.ai` | token endpoint (JWT profile grant) | No: the endpoint is derived from the issuer. Needs a mctl-glovo code change (optional `ZITADEL_TOKEN_URL`) |
| C3 | mctl-api `c2-control-token-refresher` sidecar (same `token-refresher` binary, `bootstrap/templates/mctl-platform/mctl-api.yaml:938-956`, `apiC2Control` in `bootstrap/values.yaml`) | `ZITADEL_ISSUER=https://auth.mctl.ai` | token endpoint | No: same binary as C2 |
| C4 | mctl-api upstream sign-in (`OAUTH_UPSTREAM: "zitadel"`, `mctl-api.yaml:303-314`) | issuer in mctl-api code/secret | discovery, token exchange, JWKS | Unknown: depends on mctl-api code (cross-repo) |
| C5 | Grafana (`bootstrap/templates/observability/monitoring.yaml:505-510`) | `auth_url`, `token_url`, `api_url` set individually | token, userinfo | **Yes**: `token_url` and `api_url` are separate keys. `auth_url` stays public |
| C6 | mctl-portal/Backstage sign-in (`mctl-portal.yaml:458,473,487`) | `metadataUrl: https://auth.mctl.ai/.well-known/openid-configuration` | discovery, then token/JWKS from the document | Partly: only discovery moves. Token and JWKS URLs come from the (public) document |
| C7 | mctl-portal `oidcProvider.zitadel.issuer` (`mctl-portal.yaml:570-571`) | `issuer: https://auth.mctl.ai` | discovery, token, JWKS | No (portal code, cross-repo) |
| C8 | Argo CD (`platform-gitops/argocd/values.yaml:130-132`, `oidc.config`) | `issuer` only | discovery, token, JWKS | No |
| C9 | Argo Workflows SSO (`bootstrap/templates/core-infra/argo-workflows.yaml:59-61`) | `issuer` only | discovery, token, JWKS | No (`issuerAlias` exists but would invert issuer semantics; not used) |
| C10 | Forgejo (`bootstrap/templates/data/forgejo.yaml:147`) | `autoDiscoverUrl` | discovery, then endpoints from the document | No |
| C11 | zitadel-iac Job | already in-cluster (see above) | System API | n/a, already internal |
| X | Blackbox / access-login probe (`infra-components/observability/blackbox/vmprobes.yaml:138-141`, `access-login-probe-script.yaml`) | public by design | outside-in | Exception class "outside-in probe" (ADR 0005) |

Tenant service values (`services/*/*/values.yaml`) contain no auth.mctl.ai
issuer or JWKS URL. The `*_ISSUER` values there point to other issuers
(`api.mctl.ai`, `tg.mctl.ai`, `alice.mctl.ai`, `app.mctl.ai/api/oidc-provider`,
Cloudflare Access) and belong to #3279.

### Deployed state checked

- `$MCTL_GITOPS_ROOT/services/` grep for `zitadel`/`auth.mctl.ai`: only
  `labs/coolify-mcp` (OIDC client secret written by zitadel-iac; the
  browser-side "Log in with MCTL"). No server-side JWKS/introspection URL to
  auth.mctl.ai in tenant services. This matches the clone.
- `mctl_list_services(team=admins)`: complete=true. It lists only catalogue
  services (mctl-agents-worker*, mctl-design, mctl-docs, mctl-support,
  mctl-web, umami). None of them configures auth.mctl.ai.
- `mctl_get_service_status(admins, mctl-glovo)`: "ArgoCD application not
  found". mctl-glovo, mctl-api, mctl-portal, ZITADEL, Argo CD, Argo Workflows,
  Forgejo and Grafana are bootstrap/platform Applications. The catalogue tools
  cannot see them. Their deployed config was **not observed**. The table above
  is the gitops source of truth (`bootstrap/values.yaml`: `mctlGlovo.control:
  true`, `apiC2Control.enabled: true`), not a live read. See Open questions.
- The ZITADEL issuer and header behaviour on the internal Service was **not
  observed** in this run (tools are read-only and have no in-cluster exec).
  Task 1 is that probe.

## Proposed solution

### 1. One internal fetch endpoint: `auth-internal` in the `zitadel` namespace

Most caller libraries cannot add `x-zitadel-instance-host` to their requests.
Only the zitadel Terraform provider can. Pointing them at
`zitadel.zitadel.svc.cluster.local:8080` directly would therefore resolve no
instance. Registering an internal domain on the instance would let ZITADEL
derive the issuer from the internal host, which breaks condition 1. Instead,
add a small header-injecting reverse proxy, new manifests in
`platform-gitops/infra-components/identity/zitadel/`:

- `internal-proxy.yaml`: ConfigMap + Deployment (`nginx-unprivileged`, pinned
  by digest, 1 replica, 10m/32Mi requests, read-only root FS, non-root) +
  ClusterIP Service `auth-internal` port 8080. The full internal URL is
  `http://auth-internal.zitadel.svc.cluster.local:8080`. The NGINX config:
  - forwards to `zitadel.zitadel.svc.cluster.local:8080` (Service name
    confirmed from the rendered chart in the first PR);
  - sets `x-zitadel-instance-host: auth.mctl.ai`, and also
    `x-zitadel-public-host: auth.mctl.ai` and/or `Host: auth.mctl.ai` +
    `X-Forwarded-Proto: https`, if the probe shows ZITADEL needs them to print
    `https://auth.mctl.ai` as issuer. The probe result fixes the header set;
    nothing is guessed in the manifest;
  - **path allowlist** (exact `location =` blocks): `GET
    /.well-known/openid-configuration`, `GET /oauth/v2/keys`, `POST
    /oauth/v2/token`, `POST /oauth/v2/introspect`, `GET|POST
    /oidc/v1/userinfo`. `location /` returns 404. Authorize, Login UI,
    end_session, Console, the management APIs and `/debug` are therefore
    unreachable on the internal path (conditions 4 and 5). This mirrors the
    edge deny in `debug-edge-deny.yaml`;
  - strips any client-supplied `x-zitadel-*` headers before setting its own,
    so a caller cannot pick another instance.
- `networkpolicy.yaml` additions:
  - `allow-auth-internal-ingress`: :8080 on the proxy pods, only from
    namespaces of switched callers. This list grows one PR at a time; the first
    entry is `mctl-glovo`;
  - add the proxy pods (`app.kubernetes.io/name: zitadel-internal-proxy`) to
    `allow-zitadel-http`'s `from`;
  - egress for the proxy: DNS + the zitadel API pods :8080 only, in the
    existing `zitadel` egress-allowlist pattern.
- Each switched caller's namespace gets an egress rule to
  `namespace zitadel, pod zitadel-internal-proxy, port 8080`. The caller keeps
  its existing public 443 egress until its rollback window has passed.

Discovery fetched through the proxy still lists the **public** endpoints (as
long as ZITADEL prints its public host). A library that follows the document
therefore still calls the token endpoint publicly. Only callers with separate
URL settings benefit, which is condition 2 by construction.

### 2. Read-only probe before any switch (task 1)

Use `kubectl -n zitadel port-forward svc/zitadel 18080:8080`, which bypasses
NetworkPolicy and changes no manifest, then curl with each header variant:
none; `x-zitadel-instance-host`; plus `x-zitadel-public-host`; `Host` +
`X-Forwarded-Proto`. Record for each: HTTP status, `issuer` and every
`*_endpoint` in discovery, and JWKS `kid` set. Compare with the public
`https://auth.mctl.ai/.well-known/openid-configuration` (`diff` must be
empty). Introspection with a throwaway token: the `iss` field must equal
`https://auth.mctl.ai`. The results go into the runbook. If no header variant
gives a byte-identical document, stop and re-plan; do not configure an
internal domain on the instance.

### 3. Switch order (one caller per PR)

1. **C1 mctl-glovo control JWKS** (gitops-only): change
   `GLOVO_C2_CONTROL_JWKS_URL` to
   `http://auth-internal.zitadel.svc.cluster.local:8080/oauth/v2/keys`.
   `GLOVO_C2_CONTROL_ISSUER` is unchanged. Add the glovo egress rule and the
   proxy ingress entry. JWKS is public data, so the plaintext question does not
   arise. Precondition: the mctl-glovo JWKS fetcher accepts an `http://` URL.
   Check in the mctl-glovo repo; if it refuses, that is a code follow-up and C1
   waits.
2. **C5 Grafana**: `token_url` and `api_url` move to the internal URL;
   `auth_url` stays public. Gated on the plaintext open question, because the
   token request carries the client secret and the code.
3. **C2/C3 token-refresher**: needs mctl-glovo to add an optional
   `ZITADEL_TOKEN_URL` (the JWT assertion `aud` stays `ZITADEL_ISSUER`).
   Gitops switches after that release. Same plaintext gate.
4. **C4 mctl-api upstream**, **C7 portal oidcProvider**: cross-repo issues
   asking for a separate JWKS/token URL setting (for example go-oidc
   `NewRemoteKeySet` with an explicit URL while still verifying `iss`). Until
   then they are exceptions.
5. **C6, C8, C9, C10**: justified exceptions, because their library takes the
   issuer or discovery URL only and derives every endpoint from it. C6 could
   move only the discovery fetch, which is not worth a separate route. Each is
   recorded with its reason in the #3284 allowlist (class "OIDC issuer
   string") and in the runbook inventory.

### 4. Runbook and regression suite

New `docs/runbooks/zitadel-internal-endpoint.md`:

- the probe results;
- the caller inventory table (switch / exception + reason);
- the per-caller rollback;
- the regression checklist, to run before and after each switch:
  - MCP connector OAuth against mctl-api: discovery, DCR and CIMD, authorize,
    token, refresh;
  - token validation in the switched resource server: valid token accepted;
  - **negative**: a token with a wrong `iss` is rejected, and a token signed by
    a key not in the JWKS is rejected;
  - the public discovery is unchanged;
  - the Cloudflare GraphQL query of #3144, filtered to the cluster egress IPs
    and host `auth.mctl.ai`.

Link the runbook from CLAUDE.md "Secrets Management" next to the other
runbooks, and from `docs/runbooks/zitadel.md`.

## Alternatives

- **Callers call the ZITADEL Service directly with the instance header.**
  This has no new component, but only the Terraform provider can set headers.
  go-oidc, Grafana, Backstage and Argo CD cannot, so in practice it switches
  nobody. It also exposes every ZITADEL path in-cluster. Dropped.
- **Register an internal domain (or trusted domain) such as
  `zitadel.zitadel.svc.cluster.local` on the instance.** ZITADEL builds the
  issuer and endpoint URLs from the request host. Tokens minted, and
  discovery served, on that host would then carry an internal `iss`. That
  violates condition 1 and breaks exact issuer matching. Dropped. It is
  revisited only if the probe proves the issuer stays public, which is not
  expected.
- **ClusterIP-only Traefik entrypoint with a headers middleware.** ADR 0005
  allows it. But it changes the cluster-wide Traefik release and its
  entrypoints, and every router there inherits `TLSOption default`, which
  would need a carve-out. That is a larger blast radius than a self-contained
  proxy in the `zitadel` namespace. Dropped for now. If more internal routes
  need the same pattern later (#3279), it can replace the proxy.
- **CoreDNS rewrite of auth.mctl.ai / grey-cloud DNS.** Rejected by ADR 0005
  (mTLS handshake failure; loss of the external perimeter).

## Platform impact

- **Migrations:** none. Additive manifests, then per-caller value changes.
- **Backward compatibility:** the issuer, the public route and browser flows
  are untouched. Callers that do not switch see no change. Each switch is
  reversible by restoring one value.
- **Resources:** one NGINX pod, about 10m CPU and 32Mi requested. It is a
  single point of failure for switched callers. Mitigations: callers keep
  cached JWKS (fetch failure means stale keys, not rejection, in most
  libraries); a `zitadel-internal-proxy` blackbox probe of
  `/.well-known/openid-configuration` through the Service plus an alert in
  `vm-rules/zitadel-alerts.yaml`; 2 replicas if the probe shows it is needed.
- **Security:**
  - The path allowlist means the internal endpoint exposes strictly less than
    the public one.
  - The NetworkPolicy admits only switched namespaces.
  - Client-supplied `x-zitadel-*` headers are stripped.
  - Validators keep verifying signature, `iss`, `aud` and `exp`.
  - Plaintext in-cluster transport is the residual risk. Moving only
    public-data fetches first contains it until the owner decides (open
    question).
- **Risks:**
  - (a) Wrong header set leads to a wrong issuer. Mitigation: the byte-diff
    probe gates the first deploy, and regression T2 re-checks it after deploy.
  - (b) ZITADEL upgrade changes header semantics. Mitigation: the proxy
    blackbox probe compares `issuer`, and the runbook adds it to the ZITADEL
    upgrade checklist.
  - (c) A caller library refuses `http://`. Mitigation: verified per caller
    before its PR; otherwise it stays an exception.

## Open questions

- ZITADEL v4.20.5 header semantics (instance-host vs public-host vs Host) on
  the internal path: not observed. Task 1 decides.
- Plaintext token/introspection traffic in the pod network: owner decision
  needed before switching C2, C3 and C5. Whether the CNI encrypts node-to-node
  traffic was not checked.
- Live config of the platform Applications (mctl-glovo, mctl-api, Grafana,
  portal) could not be read with the catalogue tools ("ArgoCD application not
  found" for mctl-glovo). The gitops source was used instead.
- Callers that rely on code defaults in other repos are invisible from here.
  They are found through the Cloudflare query and code search (task 3).
