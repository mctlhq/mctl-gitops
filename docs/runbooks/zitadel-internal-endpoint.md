# ZITADEL internal OIDC endpoint (auth-internal)

Step 1 of #3282 (issue #3302). Adds an in-cluster TLS endpoint,
`https://auth-internal.zitadel.svc.cluster.local:8443`, for server-side OIDC
calls. The issuer stays `https://auth.mctl.ai`. No caller is switched and no
namespace is admitted yet. Manifests:
`platform-gitops/infra-components/identity/zitadel/internal-ca.yaml`,
`internal-proxy.yaml` and `networkpolicy.yaml`.

## How it works

- ZITADEL serves plain HTTP on Service `zitadel`:8080 and resolves the MCTL
  instance only when the request carries `x-zitadel-instance-host: auth.mctl.ai`
  (probe of 2026-12-06: that header alone gives documents byte-identical to
  the public route).
- The `zitadel-internal-proxy` Deployment (Envoy, image pinned by digest)
  terminates TLS on 8443 with the `auth-internal-tls` leaf, drops every
  client `x-zitadel-*` header, sets `x-zitadel-instance-host`, and forwards
  only `/.well-known/openid-configuration`, `/oauth/v2/keys`,
  `/oauth/v2/token` and `/oidc/v1/userinfo`. Everything else gets 404 from
  the proxy. Paths are normalized and escaped slashes are rejected.
- The proxy has no admin listener and no plaintext listener.
- `allow-auth-internal-ingress` has an empty `from` list: no namespace can
  reach 8443 until a switch PR adds a peer.

## Reload mechanism (decision)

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

## CA distribution to callers (planned, not done)

The CA (`auth-internal-ca`, namespace-scoped Issuer, key never leaves
`zitadel`) signs only the proxy leaf. Only `ca.crt` is distributed.
Recommended for step 2 and later: a trust-manager `Bundle` that writes
`ca.crt` plus the public roots into a ConfigMap in each admitted caller
namespace (Go's `SSL_CERT_FILE` replaces the system roots, so the roots must
be in the same file). Fallback if trust-manager is refused: a per-namespace
ConfigMap copy of `ca.crt`. A CA rotation needs a caller restart.

## Post-merge verification (run by the lead)

Results are recorded here. Never use `curl -k`.

| Test | Command / expectation | Result |
|---|---|---|
| T1 | port-forward, `curl --cacert ca.crt --resolve auth-internal.zitadel.svc.cluster.local:18443:127.0.0.1 https://auth-internal.zitadel.svc.cluster.local:18443/.well-known/openid-configuration` and `/oauth/v2/keys`; `diff` against `https://auth.mctl.ai` | |
| T2 | `/oauth/v2/authorize`, `/ui/v2/login`, `/ui/console`, `/debug/metrics`, `/`, `//oauth/v2/keys/../../ui/console` all 404 | |
| T3 | request with `x-zitadel-instance-host: evil.example` and `x-zitadel-public-host: evil.example` still returns `issuer: https://auth.mctl.ai` | |
| T4 | plain HTTP to the Service port is refused (TLS error or reset) | |
| T5 | `cmctl renew -n zitadel auth-internal-tls`; `openssl s_client` shows the new serial; pod restart count unchanged | |
| T6 | from a pod in another namespace, a connection to port 8443 times out | |

Open point: the proxy rewrites `Host` to `zitadel.zitadel.svc.cluster.local:8080`.
If the T1 diff shows a difference, change `host_rewrite_literal` (one line).

## Rollback

Revert the PR. No caller uses the endpoint yet, so nothing else changes.
ZITADEL and the public route are never modified. Argo CD (prune) removes the
proxy Deployment, Service and ConfigMap, the CA chain, the two new
NetworkPolicies and the extra `allow-zitadel-http` peer. If cert-manager's
`--enable-certificate-owner-ref` is off, delete the Secrets by hand:
`kubectl -n zitadel delete secret auth-internal-ca auth-internal-tls`.
