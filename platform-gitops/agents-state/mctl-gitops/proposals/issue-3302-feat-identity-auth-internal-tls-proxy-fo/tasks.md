# Tasks: issue-3302-feat-identity-auth-internal-tls-proxy-fo

One PR in `mctlhq/mctl-gitops`, branch from `main`. No caller is switched.

- [ ] 1. Add `platform-gitops/infra-components/identity/zitadel/internal-ca.yaml`:
  - Issuer `auth-internal-selfsigned` (selfSigned, wave -2);
  - Certificate `auth-internal-ca` (`isCA: true`, ECDSA P-256, 87600h,
    wave -2);
  - Issuer `auth-internal-ca` (`ca.secretName: auth-internal-ca`, wave -1);
  - leaf Certificate `auth-internal-tls`: `dnsNames` only
    `auth-internal.zitadel.svc.cluster.local`, 2160h duration, 720h
    `renewBefore`, `rotationPolicy: Always`, `server auth` usage, wave -1.

  Add header comments for the CA scope and for "the key never leaves the
  namespace".
  DoD: the file renders; there is exactly one DNS SAN; no ClusterIssuer is
  added.
- [ ] 2. Add `platform-gitops/infra-components/identity/zitadel/internal-proxy.yaml`
  (depends on 1):
  - ConfigMap `zitadel-internal-proxy` with `envoy.yaml` and `tls-sds.yaml`
    (design section 2):
    - no admin block;
    - one TLS listener on 8443, using SDS with `watched_directory`
      `/etc/envoy/tls`;
    - path normalization flags;
    - a Lua filter that strips every `x-zitadel-*` request header;
    - `x-zitadel-instance-host: auth.mctl.ai` added with
      `OVERWRITE_IF_EXISTS_OR_ADD`;
    - four exact-path routes to cluster `zitadel`
      (`zitadel.zitadel.svc.cluster.local:8080`, with Host rewritten to that
      value);
    - a catch-all `direct_response` 404.
  - Deployment `zitadel-internal-proxy`:
    - `envoyproxy/envoy:distroless-v1.<x>@sha256:<digest>`;
    - uid/gid 65532, `runAsNonRoot`, `readOnlyRootFilesystem`, no privilege
      escalation, `drop: [ALL]`, `seccompProfile: RuntimeDefault`;
    - `automountServiceAccountToken: false`;
    - requests 10m/32Mi, limits 200m/128Mi;
    - tcpSocket probes on `https`;
    - Secret `auth-internal-tls` mounted without `subPath`;
    - `/tmp` emptyDir;
    - sync-wave 3.
  - Service `auth-internal`: ClusterIP, port 8443 `https` only.

  DoD: the image reference carries a digest; the Service and the pod expose
  no port other than 8443; a local `envoy --mode validate -c envoy.yaml` (in
  the pinned image) passes; the PR description quotes its output.
- [ ] 3. Edit `platform-gitops/infra-components/identity/zitadel/networkpolicy.yaml`
  (depends on 2):
  - add the `app.kubernetes.io/name: zitadel-internal-proxy` pod peer to
    `allow-zitadel-http`;
  - add `allow-auth-internal-ingress` (proxy pods, `ingress: []`, with a
    comment that switch PRs add callers on 8443);
  - add `allow-auth-internal-proxy-egress` (proxy pods to the ZITADEL
    `start` pods on TCP 8080 only, with a comment that DNS comes from
    `allow-dns-egress`);
  - update both header comment tables.

  DoD: no namespace selector admits 8443; the proxy's egress names only DNS
  (existing rule) and zitadel:8080.
- [ ] 4. Create or extend `docs/runbooks/zitadel-internal-endpoint.md` with:
  - the probe facts;
  - the reload mechanism (Envoy SDS `watched_directory`) and how to check
    the served certificate;
  - the planned CA distribution (trust-manager `Bundle` recommended,
    per-namespace ConfigMap as fallback; not done in this PR);
  - the T1/T5 commands with empty result slots;
  - the rollback note.

  Add a one-line pointer from `docs/runbooks/zitadel.md`.
  DoD: the runbook names both decisions, and nothing in it claims a caller
  is switched.
- [ ] 5. Open the PR (depends on 1-4). The description carries the issue's
  rollback note verbatim and the Envoy validate output.
  DoD: `validate` and `reserved-hosts` are green.

## Tests

- [ ] T0 (implementer, pre-PR): run `kubeconform -strict` the way
  `validate-manifests.yml` does on the three changed manifests, and run
  `envoy --mode validate` on the ConfigMap's `envoy.yaml` with the pinned
  image.
- [ ] T1 (lead, post-merge): run `kubectl -n zitadel port-forward
  svc/auth-internal 18443:8443`, then `curl --cacert <auth-internal-ca ca.crt>
  --resolve auth-internal.zitadel.svc.cluster.local:18443:127.0.0.1` for
  discovery and keys. Each body is byte-identical (`diff`) to the one from
  `https://auth.mctl.ai`. Never use `-k`.
- [ ] T2 (lead): through the same port-forward, `/oauth/v2/authorize`,
  `/ui/v2/login`, `/ui/console`, `/debug/metrics`, `/` and
  `//oauth/v2/keys/../../ui/console` all return 404.
- [ ] T3 (lead): a request carrying `x-zitadel-instance-host: evil.example`
  (and `x-zitadel-public-host: evil.example`) to discovery still returns
  `issuer: https://auth.mctl.ai`.
- [ ] T4 (lead): a plain-HTTP request to the Service port is refused, with a
  TLS error or a reset and no HTTP response.
- [ ] T5 (lead): `cmctl renew -n zitadel auth-internal-tls`, then
  `openssl s_client` through the port-forward shows the new serial or
  `notAfter`, and the pod restart count is unchanged.
- [ ] T6 (lead): from a pod in any other namespace, a connection to
  `auth-internal.zitadel.svc.cluster.local:8443` times out, because no caller
  is admitted.

Results of T1 to T6 go into `docs/runbooks/zitadel-internal-endpoint.md`.

## Rollback

Revert the PR. No caller uses the endpoint yet, so nothing else changes.
ZITADEL and the public route are never modified. Argo CD (prune: true)
removes:
- the proxy Deployment, Service and ConfigMap;
- the CA chain: Issuers, Certificates, and their Secrets via cert-manager's
  owner handling, or manually with
  `kubectl -n zitadel delete secret auth-internal-ca auth-internal-tls` if
  `--enable-certificate-owner-ref` is off;
- the two new NetworkPolicies;
- the extra `allow-zitadel-http` peer.
