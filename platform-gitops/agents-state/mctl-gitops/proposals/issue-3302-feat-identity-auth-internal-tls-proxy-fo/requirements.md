# auth-internal: TLS proxy for in-cluster OIDC calls to ZITADEL (#3282 step 1)

## Context

Server-side OIDC calls from inside the cluster (discovery, JWKS, token,
userinfo) go to the public `https://auth.mctl.ai` today. That route goes out
through Cloudflare and back in through Traefik's origin mTLS. Issue #3282
(epic mctlhq/.github#462, ADR 0005) moves these calls inside the cluster and
keeps the issuer `https://auth.mctl.ai` unchanged. The #3282 proposal
described a multi-PR program and the implementer refused it as
`refused-blocked`. This issue is step 1 of that program, split out as one PR:
add the internal endpoint. No caller is switched in this PR.

ZITADEL v4.20.5 serves its API on Service `zitadel` (namespace `zitadel`),
port 8080, in plain HTTP. It resolves the MCTL instance only when the request
carries `x-zitadel-instance-host: auth.mctl.ai`. Most caller libraries cannot
set that header, and none of them should talk plaintext across namespaces. So
the change adds a small TLS-terminating reverse proxy, `auth-internal`. The
proxy injects the header, allows only four OIDC paths, and serves a
certificate from a new namespaced internal CA. Callers are admitted later,
one switch PR at a time.

## User stories

- AS a platform engineer I WANT an in-cluster TLS endpoint that serves the
  MCTL instance's public OIDC documents and token/userinfo endpoints SO THAT
  later switch PRs can move server-side callers off the public route one at a
  time.
- AS a security reviewer I WANT that endpoint to expose only the four OIDC
  paths, to ignore client-supplied `x-zitadel-*` headers, and to speak TLS
  only SO THAT it adds no new attack surface on ZITADEL.
- AS an on-call operator I WANT the proxy to pick up a renewed leaf
  certificate without a restart SO THAT certificate renewal is not an
  operational event.

## Acceptance criteria (EARS)

- WHEN a client sends `GET /.well-known/openid-configuration` or
  `GET /oauth/v2/keys` to `https://auth-internal.zitadel.svc.cluster.local:8443`
  THE SYSTEM SHALL return a body byte-identical to the same document fetched
  from `https://auth.mctl.ai`, with `issuer: https://auth.mctl.ai`.
- WHEN a request reaches `/oauth/v2/token` or `/oidc/v1/userinfo` on the proxy
  THE SYSTEM SHALL forward it to `zitadel.zitadel.svc.cluster.local:8080`
  with `x-zitadel-instance-host: auth.mctl.ai`.
- WHEN a request targets any other path, including `/oauth/v2/authorize`,
  `/ui/v2/login`, `/ui/console`, `/debug/metrics`, `/` and path variants that
  normalize outside the allowlist, THE SYSTEM SHALL answer 404 from the proxy
  and SHALL NOT forward it upstream.
- IF a client sends any header whose name starts with `x-zitadel-` THEN THE
  SYSTEM SHALL drop it before forwarding. The only `x-zitadel-*` header
  upstream is the proxy's own `x-zitadel-instance-host: auth.mctl.ai`.
- WHILE the proxy runs THE SYSTEM SHALL listen only on TLS port 8443,
  serving the `auth-internal-tls` leaf (single DNS SAN
  `auth-internal.zitadel.svc.cluster.local`) signed by the internal CA. It
  SHALL expose no plaintext listener and no admin listener on a pod or
  Service port.
- WHEN cert-manager renews `auth-internal-tls` THE SYSTEM SHALL serve the
  new certificate to new connections without a pod restart.
- WHILE the proxy runs THE SYSTEM SHALL run with an image pinned by digest,
  as non-root, with a read-only root filesystem, without privilege escalation,
  with all capabilities dropped, and with CPU and memory requests and limits.
- WHILE no caller switch PR has merged THE SYSTEM SHALL admit no namespace to
  the proxy's port 8443: `allow-auth-internal-ingress` has an empty `from`
  list.
- THE SYSTEM SHALL admit the proxy pods to ZITADEL :8080 in
  `allow-zitadel-http`, and SHALL limit the proxy's egress to DNS and the
  ZITADEL API pods on :8080.
- THE SYSTEM SHALL leave ZITADEL's configuration (`ExternalDomain`, issuer,
  instance domains), the public `auth.mctl.ai` Ingress and IngressRoutes,
  Traefik and origin mTLS unchanged.
- WHEN the PR is opened THE SYSTEM SHALL pass `validate-manifests.yml`
  (`validate`) and `reserved-hosts`. The PR description SHALL carry the
  rollback note from the issue.
- THE SYSTEM SHALL record in `docs/runbooks/zitadel-internal-endpoint.md` the
  reload mechanism chosen and the planned CA distribution to caller
  namespaces.

## Out of scope

- Switching any caller (Grafana, mctl-glovo, mctl-api, mctl-portal, Argo CD,
  Argo Workflows, Forgejo), admitting any caller namespace, and adding caller
  egress rules.
- Distributing the CA certificate to other namespaces, and installing
  trust-manager.
- Monitoring and alerting for the endpoint, including certificate-expiry
  probes (runbook steps 2 to 5).
- The caller inventory and the cross-repo code changes (for example a
  separate token URL in mctl-glovo).
- A TLS listener on ZITADEL itself, or any ZITADEL instance-domain change.
- `/oauth/v2/introspect`. The #3282 design listed it, but this issue
  allowlists exactly four paths. Adding it later is a one-line change in a
  caller's switch PR, if a caller needs it.
- Running the post-merge verification (T1/T5). The lead runs it and records
  the results in the runbook.

## Open questions

- `docs/runbooks/zitadel-internal-endpoint.md` is cited by the issue as the
  source of the 2026-12-06 probe and of the step order, but it is not in the
  clone (HEAD `e69677c`) or on GitHub `main` (contents API 404). Assumption:
  it arrives through another PR. If it is on `main` when this PR is
  implemented, the implementer appends a section. Otherwise the implementer
  creates the file with the probe facts from the issue body plus the two
  decisions. Either outcome is acceptable.
- Host header toward ZITADEL. The probe proves that `x-zitadel-instance-host`
  alone gives byte-identical documents. It does not record which `Host` was
  sent. The design rewrites `Host` to `zitadel.zitadel.svc.cluster.local:8080`,
  matching the zitadel-iac provider's `domain`. The lead's T1 diff confirms
  this; if it differs, the fix is one config line.
- Method restriction per path (for example GET-only for discovery and keys)
  is not asked for. The design does not restrict methods, so ZITADEL's own
  method handling applies. This can be tightened later.
