# Design: issue-3302-feat-identity-auth-internal-tls-proxy-fo

## Current state

- `platform-gitops/bootstrap/templates/core-infra/zitadel.yaml`: Argo CD
  Application `zitadel` (namespace `zitadel`, project `default`, automated
  prune + selfHeal, `ServerSideApply=true`). It has three sources:
  - the ZITADEL chart 10.3.0, with images pinned to v4.20.5;
    `ExternalDomain: auth.mctl.ai`, `ExternalPort: 443`,
    `ExternalSecure: true`, `TLS.Enabled: false`. The API therefore speaks
    plain HTTP on Service `zitadel`:8080;
  - the raw-manifest directory
    `platform-gitops/infra-components/identity/zitadel/`;
  - `helm-charts/zitadel-iac`.

  Any new YAML file placed in the raw-manifest directory syncs with the
  Application. No bootstrap change is needed.
- `platform-gitops/infra-components/identity/zitadel/networkpolicy.yaml`:
  - Ingress: `default-deny-ingress`, then `allow-zitadel-http` (pods
    `app.kubernetes.io/{name: zitadel, instance: zitadel, component: start}`
    on :8080). It admits the `traefik` and `monitoring` namespaces, the
    `zitadel-login` pods and the `zitadel-iac` pods.
  - Egress: `default-deny-egress`, then `allow-dns-egress` (all pods,
    kube-system :53 UDP/TCP). `allow-login-to-zitadel-egress` and
    `allow-zitadel-iac-egress` are the precedent for "egress to the API pods
    :8080 only".
- `platform-gitops/infra-components/identity/zitadel/login-service-key.yaml`
  and `iac-key.yaml`: the cert-manager pattern in this namespace. A namespaced
  `Issuer zitadel-selfsigned` (`selfSigned: {}`, sync-wave -2) and
  Certificates at sync-wave -1. No CA-type Issuer exists in the repository,
  and no trust-manager is installed (issue probe; repo grep for
  `trust.cert-manager` finds only proposals).
- `platform-gitops/helm-charts/zitadel-iac/iac/provider.tf`: the only
  in-cluster caller today. It uses `domain = "zitadel.zitadel.svc.cluster.local"`,
  `insecure = true`, and
  `transport_headers = { "x-zitadel-instance-host" = "auth.mctl.ai" }`. This
  is the precedent for the header and the upstream host name.
- `platform-gitops/infra-components/identity/zitadel/debug-edge-deny.yaml`:
  the public edge already denies `/debug`. The internal proxy's path
  allowlist mirrors that intent.
- Image convention in `infra-components`: Docker Hub images, either
  `repo:tag` or `repo:tag@sha256:...`, for example
  `ubuntu/squid@sha256:...` and `python:3.13.16-alpine@sha256:...`.
- CI: `.github/workflows/validate-manifests.yml` runs `kubeconform -strict`
  over the manifests (job `validate`). `reserved-hosts` (same workflow, line
  1614) evaluates the reserved-host CEL policies against every Ingress and
  IngressRoute. This change adds neither, so `reserved-hosts` is unaffected.
- `docs/runbooks/zitadel-internal-endpoint.md`: **absent** in the clone and on
  GitHub `main`. `docs/runbooks/zitadel.md` exists.
- The #3282 proposal
  (`platform-gitops/agents-state/mctl-gitops/proposals/issue-3282-feat-identity-route-server-side-oidc-cal/design.md`,
  section 1) already sketched this endpoint. This design narrows it to the
  scope of #3302 and fixes the open choices.

Deployed state checked:
- `$MCTL_GITOPS_ROOT` (`/workdir/mctl-gitops/platform-gitops`), which is at
  the same commit `e69677c` as the clone:
  `infra-components/identity/zitadel/` holds the same six files. There is no
  `internal-*.yaml` and no `docs/runbooks/zitadel-internal-endpoint.md`.
- `gh api repos/mctlhq/mctl-gitops/contents/docs/runbooks/zitadel-internal-endpoint.md`
  returned 404 on `main`. The runbook has not merged.
- ZITADEL is a bootstrap Application, not a catalogue service. The #3282
  investigation recorded that `mctl_get_service_status` cannot see such
  Applications, so no mctl MCP call was made here. The live ZITADEL Service
  name, its labels and the header behaviour were **not observed** in this
  run. They are taken from the issue's 2026-12-06 probe and from the chart
  values and NetworkPolicy selectors in gitops.

## Proposed solution

All new resources live in `platform-gitops/infra-components/identity/zitadel/`
and sync with the existing `zitadel` Application.

### 1. `internal-ca.yaml`: the internal CA chain (cert-manager)

| Kind | Name | Sync-wave | Notes |
|---|---|---|---|
| Issuer | `auth-internal-selfsigned` | -2 | `selfSigned: {}`. A separate Issuer from `zitadel-selfsigned`, so this chain does not share an object with the login/iac keys. |
| Certificate | `auth-internal-ca` | -2 | `isCA: true`, `commonName: auth-internal-ca`, ECDSA P-256, `duration: 87600h` (10 years), `renewBefore: 720h`, secret `auth-internal-ca`, issued by `auth-internal-selfsigned`. |
| Issuer | `auth-internal-ca` | -1 | `ca.secretName: auth-internal-ca`. |
| Certificate | `auth-internal-tls` | -1 | `dnsNames: [auth-internal.zitadel.svc.cluster.local]` only. `duration: 2160h`, `renewBefore: 720h`, ECDSA P-256, `rotationPolicy: Always`, `usages: [server auth, digital signature]`, secret `auth-internal-tls`. |

Header comments in the file state four things:
- the CA key never leaves `zitadel`;
- only the CA certificate (`ca.crt`) is ever distributed;
- the CA signs nothing but this leaf;
- a CA rotation is a planned change that requires a caller restart.

The CA lifetime of ten years follows `login-service-key.yaml`.

Sync waves -2 and -1 order the chain within one sync. A Certificate whose
Issuer is not ready yet only retries, so the order is a convenience, not a
correctness need.

### 2. `internal-proxy.yaml`: Envoy, with file-watched SDS

**Reload mechanism: Envoy, with the leaf delivered through file-based SDS
(`path_config_source` + `watched_directory`).** Kubelet updates a mounted
Secret by atomically swapping the `..data` symlink. Envoy watches the mount
directory, re-reads the SDS file, and so re-reads `tls.crt` and `tls.key`.
New connections get the renewed leaf with no restart, no second container and
no `shareProcessNamespace`. The nginx-plus-sidecar option was dropped
(see Alternatives).

Resources:

- **ConfigMap `zitadel-internal-proxy`**, with two keys.
  - `envoy.yaml` (static bootstrap):
    - **No `admin:` block.** Envoy then opens no admin listener.
    - Listener `auth_internal` on `0.0.0.0:8443`. A `DownstreamTlsContext`
      takes `tls_certificate_sds_secret_configs` named `auth_internal_tls`,
      with `sds_config.path_config_source` pointing at
      `/etc/envoy/sds/tls-sds.yaml` and `watched_directory.path`
      `/etc/envoy/tls`. The TLS minimum is TLSv1_2, and ALPN is h2 and
      http/1.1. This listener is the only one.
    - HCM settings:
      - `normalize_path: true`, `merge_slashes: true`,
        `path_with_escaped_slashes_action: REJECT_REQUEST`, so that
        `//oauth/v2/keys/../../ui/console` or `%2F` forms cannot slip past an
        exact match;
      - `use_remote_address: true`;
      - `server_header_transformation: PASS_THROUGH`;
      - `suppress_envoy_headers` on the router.
    - HTTP filters, in order:
      1. `envoy.filters.http.lua`, with a short inline script that walks
         `request_handle:headers()` and removes every header whose lowercase
         name starts with `x-zitadel-`. The script is about six lines and has
         no network access.
      2. `envoy.filters.http.router`.
    - Route config (one virtual host, `domains: ["*"]`):
      - four routes with an exact `path:` match:
        `/.well-known/openid-configuration`, `/oauth/v2/keys`,
        `/oauth/v2/token`, `/oidc/v1/userinfo`. Each goes to cluster
        `zitadel` with `host_rewrite_literal: zitadel.zitadel.svc.cluster.local:8080`;
      - virtual-host `request_headers_to_add`:
        `x-zitadel-instance-host: auth.mctl.ai` with
        `append_action: OVERWRITE_IF_EXISTS_OR_ADD`. This is
        belt-and-braces: even if the Lua strip failed, a forged value would
        be overwritten;
      - a final catch-all `prefix: /` with `direct_response: {status: 404}`.
    - Cluster `zitadel`: `STRICT_DNS`,
      `zitadel.zitadel.svc.cluster.local:8080`, plaintext HTTP/1.1, short
      connect timeout (2s).
  - `tls-sds.yaml`: one `envoy.extensions.transport_sockets.tls.v3.Secret`
    named `auth_internal_tls`, with `tls_certificate.certificate_chain.filename:
    /etc/envoy/tls/tls.crt` and `private_key.filename: /etc/envoy/tls/tls.key`.
    It is mounted at `/etc/envoy/sds/`.
- **Deployment `zitadel-internal-proxy`**:
  - labels `app.kubernetes.io/name: zitadel-internal-proxy`,
    `app.kubernetes.io/instance: zitadel`, `app.kubernetes.io/component: proxy`;
  - 1 replica, `annotations: argocd.argoproj.io/sync-wave: "3"`, the same
    wave as the ZITADEL Deployments;
  - `automountServiceAccountToken: false`;
  - pod `securityContext`: `runAsNonRoot: true`, `runAsUser/runAsGroup: 65532`
    (distroless nonroot), `seccompProfile: RuntimeDefault`;
  - container image
    `envoyproxy/envoy:distroless-v1.<current>@sha256:<digest>`. The
    implementer resolves the current stable tag and its linux/amd64 digest.
    The command is `envoy -c /etc/envoy/envoy.yaml --log-level warn`;
  - container `securityContext`: `readOnlyRootFilesystem: true`,
    `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`;
  - `port 8443` named `https`;
  - `readinessProbe` and `livenessProbe`: `tcpSocket: https`. This avoids
    sending probes upstream through the allowlist, and needs no admin port;
  - resources: requests `cpu: 10m`, `memory: 32Mi`; limits `cpu: 200m`,
    `memory: 128Mi`;
  - volumes:
    - ConfigMap `zitadel-internal-proxy`: `envoy.yaml` at `/etc/envoy/`,
      `tls-sds.yaml` at `/etc/envoy/sds/`;
    - Secret `auth-internal-tls` at `/etc/envoy/tls` (no `subPath`, which
      would defeat the symlink swap);
    - an `emptyDir` at `/tmp`.
- **Service `auth-internal`**: ClusterIP, port 8443 named `https`,
  `targetPort: https`, selector `app.kubernetes.io/name: zitadel-internal-proxy`.
  No other port.

### 3. `networkpolicy.yaml` changes

- `allow-zitadel-http`: add a `podSelector` peer
  `app.kubernetes.io/name: zitadel-internal-proxy`. Update the header comment
  table.
- New `allow-auth-internal-ingress`. It selects the proxy pods, with
  `policyTypes: [Ingress]` and `ingress: []`. The empty list keeps the
  "nothing admitted" state explicit, because `default-deny-ingress` already
  denies. A comment says that each caller switch PR adds its own namespace
  peer on TCP 8443. The empty list is valid for kubeconform strict and is
  semantically deny-all.
- New `allow-auth-internal-proxy-egress`. It selects the proxy pods, with
  egress to `podSelector` ZITADEL `start` pods on TCP 8080 only. DNS is
  already covered by `allow-dns-egress` (`podSelector: {}`), and the comment
  says so instead of duplicating the rule.

### 4. Runbook

Create (or extend, if it has merged by then)
`docs/runbooks/zitadel-internal-endpoint.md` with:
- the 2026-12-06 probe facts from the issue;
- the reload mechanism (Envoy SDS `watched_directory`) and why;
- how to check which certificate is served: `openssl s_client` through a
  port-forward, compare `notAfter` with the Secret;
- the planned CA distribution: **trust-manager `Bundle`** is the recommended
  path for step 2+. It writes `ca.crt` plus the public roots into a ConfigMap
  in each admitted caller namespace, which Go's `SSL_CERT_FILE` needs because
  that variable replaces the system roots. The fallback is a per-namespace
  ConfigMap copy, if trust-manager is refused. Nothing is distributed in this
  PR;
- the post-merge verification T1/T5 commands, with empty result slots for
  the lead;
- the rollback note.

## Alternatives

1. **nginx-unprivileged plus a reload sidecar** (`shareProcessNamespace:
   true`, sidecar loops on the Secret mount and sends `nginx -s reload`).
   This is familiar (mctl-web uses nginx-unprivileged). It was dropped for
   four reasons:
   - it needs a second container and image, and a shared PID namespace in
     the namespace that holds ZITADEL's masterkey;
   - it needs a hand-written watch loop, and its failure is silent;
   - nginx can only drop arbitrary `x-zitadel-*` headers with
     `proxy_pass_request_headers off` plus a hand-kept header allowlist,
     which is easy to get wrong for the token endpoint (`Authorization`,
     `Content-Type`, `Content-Length`);
   - it gives no protection against path tricks beyond nginx's default
     normalization.

   Envoy does reload, prefix strip and path normalization in one container.
2. **Configure an internal domain on the ZITADEL instance** (callers hit
   `zitadel:8080` with a matching Host). The issue forbids it: the issuer
   would follow the host, and the plaintext hop would cross namespaces.
3. **ZITADEL's own TLS listener** (`TLS.Enabled: true`). This changes the
   origin that Traefik and the Login UI use. It is out of scope ("ZITADEL and
   the public route are never modified"), and it would still need the header
   injected by every caller.

## Platform impact

- **Migration / compatibility**: purely additive. No existing object is
  modified except `allow-zitadel-http`, which gains one peer. ZITADEL, the
  Login UI, the Ingress, Traefik and zitadel-iac are untouched. No caller
  changes behaviour.
- **Resources**: one pod, about 10m CPU and 32Mi memory requested. There is
  no quota object on `zitadel` in gitops.
- **Security**:
  - the proxy is reachable from no namespace until a switch PR admits one;
  - upstream access is limited to four OIDC paths;
  - the CA key stays in `zitadel`;
  - the Lua filter is the only custom code. It runs inline, without network
    or filesystem access.
- **Risks and mitigations**:
  - *Envoy SDS `watched_directory` does not pick up a renewal.* Mitigation:
    the runbook check compares the served `notAfter` with the Secret.
    Monitoring of expiry is runbook step 2 (out of scope). The leaf has 30
    days of headroom.
  - *Host rewrite differs from the probe and changes document bytes.*
    Mitigation: T1 diff by the lead before any caller switches. The fix is
    one line.
  - *Docker Hub pull rate limits.* The same exposure as other
    infra-components images. The image is pinned by digest, and the
    `platform-gitops/images/mirrors.yaml` mirror is available later if
    needed.
  - *kubeconform strict rejects the CRs* if the schema location has no
    cert-manager CRDs. The existing `login-service-key.yaml` and
    `iac-key.yaml` already pass `validate`, so the same handling applies.
