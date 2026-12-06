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
