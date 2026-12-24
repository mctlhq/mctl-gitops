# ZITADEL internal endpoint for server-side OIDC calls

Tracker: mctl-gitops#3282, part of the Edge Independence epic
(mctlhq/.github#462, ADR 0005). Server-side calls to ZITADEL (discovery,
JWKS, token, userinfo) should not cross the public ingress. The OIDC issuer
never changes: it stays `https://auth.mctl.ai` for every client, token and
discovery document.

This runbook holds the read-only probe that every later step depends on, the
decisions taken so far, and the order of the remaining work. It is extended
as each step lands.

## Probe: does ZITADEL serve the public documents on its in-cluster address?

ZITADEL selects the instance from the request host, so an in-cluster request
needs a header that names the public instance. The probe compares what the
in-cluster API returns with the public documents. It is read-only: a
port-forward changes no manifest and no NetworkPolicy, and no credential is
used.

```bash
kubectl -n zitadel port-forward svc/zitadel 18080:8080 &
PF=$!
curl -s https://auth.mctl.ai/.well-known/openid-configuration -o public-disc.json
curl -s https://auth.mctl.ai/oauth/v2/keys -o public-keys.json
for v in none ih; do
  case $v in
    none) H=() ;;
    ih)   H=(-H 'x-zitadel-instance-host: auth.mctl.ai') ;;
  esac
  curl -s "${H[@]}" http://127.0.0.1:18080/.well-known/openid-configuration -o disc-$v.json -w "$v disc %{http_code}\n"
  curl -s "${H[@]}" http://127.0.0.1:18080/oauth/v2/keys -o keys-$v.json -w "$v keys %{http_code}\n"
  cmp public-disc.json disc-$v.json && cmp public-keys.json keys-$v.json && echo "$v: byte-identical"
done
kill $PF
```

### Result of 2026-12-06 (ZITADEL v4.20.5, chart 10.3.0)

Service: `zitadel` in namespace `zitadel`, ClusterIP, port 8080 (name
`http2-server`, appProtocol `kubernetes.io/h2c`). It also answers HTTP/1.1,
which the probe used.

| Header variant | Discovery | JWKS |
| --- | --- | --- |
| none | 404 | 404 |
| `x-zitadel-instance-host: auth.mctl.ai` | 200, byte-identical to the public document | 200, byte-identical (same two `kid`) |
| `x-zitadel-instance-host` + `x-zitadel-public-host: auth.mctl.ai` | 200, byte-identical | 200, byte-identical |
| `Host: auth.mctl.ai` + `X-Forwarded-Proto: https` | 200, byte-identical | 200, byte-identical |

**Minimal header set: `x-zitadel-instance-host: auth.mctl.ai`.** With it the
in-cluster discovery document names `issuer: https://auth.mctl.ai` and the
same public `*_endpoint` URLs as the public one. Without it no instance
resolves. This matches the zitadel-iac provider, which already calls the
in-cluster address with this header
(`platform-gitops/helm-charts/zitadel-iac/iac/provider.tf`).

### Result of 2026-12-24 (ZITADEL v4.23.2, chart 10.3.0)

Same outcome as on v4.20.5 for all four header variants: 404 without a
header, and 200 with both documents byte-identical to the public ones for the
other three. The minimal header set is unchanged.

**Re-run the probe on every ZITADEL image bump** (see "Upgrades" in
`zitadel.md`). If the documents stop being byte-identical, stop every
switched caller from relying on the internal route until the difference is
understood.

## Decisions

- **No introspection probe and no dedicated probe client** (owner,
  2026-12-06). None of the server-side callers listed in the #3282 proposal
  (C1 to C10) uses introspection. They use discovery, JWKS, token and
  userinfo. zitadel-iac also cannot write to Vault: it only writes Kubernetes
  Secrets. Instead of a new credential, every caller switch proves in its own
  PR that tokens obtained over the internal route carry
  `iss: https://auth.mctl.ai` and that the caller still rejects a token with
  another issuer.
- **Transport** (owner amendment of 2026-12-06 on #3282): TLS with a verified
  peer for every caller and every path. No plaintext from callers, no
  disabled verification, no cluster-wide DNS override of `auth.mctl.ai`. The
  remaining plain leg is proxy to ZITADEL on :8080, which is the same leg the
  public route uses after Traefik. The zitadel-iac provider's
  `insecure = true` connection is existing debt, tracked in mctl-gitops#3303.
- **CA distribution.** trust-manager is not installed in the cluster (no
  `bundles.trust.cert-manager.io` CRD on 2026-12-06). The internal endpoint
  change chooses between installing it and a per-namespace copy of the CA
  certificate, and records the choice here.

## Order of the remaining work

Each step is its own issue and its own PR, so that each can be reviewed,
approved and rolled back on its own.

1. Internal endpoint (mctl-gitops#3302): an `auth-internal` TLS proxy in `zitadel` that adds the
   header above, strips client-supplied `x-zitadel-*`, serves only the
   discovery, keys, token and userinfo paths, and is admitted by a
   NetworkPolicy with an empty caller list.
2. Monitoring for the internal endpoint: a probe through verified TLS,
   certificate expiry, alerts.
3. Caller inventory across the application repositories (fetch URL separate
   from the issuer, extra CA without replacing public roots, key-cache
   lifetime), with the Cloudflare baseline per path.
4. One switch per caller, starting with C1 (mctl-glovo control JWKS) and C5
   (Grafana token and userinfo), each with the `iss` proof above, a negative
   test, a TLS peer-identity test and a rollback note.
5. Cross-repo changes for callers that cannot separate the fetch URL from the
   issuer today (mctl-glovo token-refresher, mctl-api upstream, mctl-portal
   oidcProvider).

## Step 1: auth-internal (#3302)

Step 1 of #3282 (issue #3302). Adds an in-cluster TLS endpoint,
`https://auth-internal.zitadel.svc.cluster.local:8443`, for server-side OIDC
calls. The issuer stays `https://auth.mctl.ai`. No caller is switched and no
namespace is admitted yet. Manifests:
`platform-gitops/infra-components/identity/zitadel/internal-ca.yaml`,
`internal-proxy.yaml` and `networkpolicy.yaml`.

### How it works

- ZITADEL serves plain HTTP on Service `zitadel`:8080 and resolves the MCTL
  instance only when the request carries `x-zitadel-instance-host: auth.mctl.ai`
  (probe of 2026-12-06: that header alone gives documents byte-identical to
  the public route).
- The `zitadel-internal-proxy` Deployment (Envoy, image pinned by digest)
  terminates TLS on 8443 with the `auth-internal-tls` leaf, drops every
  client `x-zitadel-*` header and any `Forwarded` or `X-Forwarded-Host`, sets
  `x-zitadel-instance-host`, and forwards
  only `/.well-known/openid-configuration`, `/oauth/v2/keys`,
  `/oauth/v2/token` and `/oidc/v1/userinfo`. Everything else gets 404 from
  the proxy. Paths are normalized and escaped slashes are rejected.
- The proxy has no admin listener and no plaintext listener.
- `allow-auth-internal-ingress` has an empty `from` list: no namespace can
  reach 8443 until a switch PR adds a peer.

### Reload mechanism (decision)

Envoy reads the leaf through file-based SDS with `watched_directory` on the
`auth-internal-tls` Secret mount. Kubelet swaps the `..data` symlink when
cert-manager renews the Secret, Envoy re-reads `tls.crt` and `tls.key`, and
new connections get the new certificate with no restart. The Secret is
mounted without `subPath`, which would defeat the swap. nginx plus a reload
sidecar was rejected: second container, shared PID namespace in the namespace
holding the ZITADEL masterkey, and a silent hand-written watch loop.

Check which certificate is served:

```
kubectl -n zitadel port-forward svc/auth-internal 18443:8443
openssl s_client -connect 127.0.0.1:18443 \
  -servername auth-internal.zitadel.svc.cluster.local </dev/null 2>/dev/null \
  | openssl x509 -noout -serial -enddate
kubectl -n zitadel get secret auth-internal-tls -o jsonpath='{.data.tls\.crt}' \
  | base64 -d | openssl x509 -noout -serial -enddate
```

The two outputs must match.

### CA distribution to callers (planned, not done)

The CA (`auth-internal-ca`, namespace-scoped Issuer, key never leaves
`zitadel`) signs only the proxy leaf. Only `ca.crt` is distributed.
Recommended for step 2 and later: a trust-manager `Bundle` that writes
`ca.crt` plus the public roots into a ConfigMap in each admitted caller
namespace (Go's `SSL_CERT_FILE` replaces the system roots, so the roots must
be in the same file). Fallback if trust-manager is refused: a per-namespace
ConfigMap copy of `ca.crt`. A CA rotation needs a caller restart.

### Post-merge verification (run by the lead)

Results are recorded here. Never use `curl -k`.

| Test | Command / expectation | Result |
|---|---|---|
| T1 | port-forward, `curl --cacert ca.crt --resolve auth-internal.zitadel.svc.cluster.local:18443:127.0.0.1 https://auth-internal.zitadel.svc.cluster.local:18443/.well-known/openid-configuration` and `/oauth/v2/keys`; `diff` against `https://auth.mctl.ai` | |
| T2 | `/oauth/v2/authorize`, `/ui/v2/login`, `/ui/console`, `/debug/metrics`, `/`, `//oauth/v2/keys/../../ui/console` all 404 | |
| T3 | request with `x-zitadel-instance-host: evil.example`, `x-zitadel-public-host: evil.example`, `X-Forwarded-Host: evil.example` and `Forwarded: host=evil.example` still returns `issuer: https://auth.mctl.ai` | |
| T4 | plain HTTP to the Service port is refused (TLS error or reset) | |
| T5 | `cmctl renew -n zitadel auth-internal-tls`; `openssl s_client` shows the new serial; pod restart count unchanged | |
| T6 | from a pod in another namespace, a connection to port 8443 times out | |

Open point: the proxy rewrites `Host` to `zitadel.zitadel.svc.cluster.local:8080`.
If the T1 diff shows a difference, change `host_rewrite_literal` (one line).

### Rollback

Revert the PR. No caller uses the endpoint yet, so nothing else changes.
ZITADEL and the public route are never modified. Argo CD (prune) removes the
proxy Deployment, Service and ConfigMap, the CA chain, the two new
NetworkPolicies and the extra `allow-zitadel-http` peer. If cert-manager's
`--enable-certificate-owner-ref` is off, delete the Secrets by hand:
`kubectl -n zitadel delete secret auth-internal-ca auth-internal-tls`.
