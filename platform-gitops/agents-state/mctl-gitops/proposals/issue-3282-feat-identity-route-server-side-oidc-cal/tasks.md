# Tasks: issue-3282-feat-identity-route-server-side-oidc-cal

- [ ] 0. Provision the introspection probe client (prerequisite of 1). One
  PR to zitadel-iac adds the dedicated client from design §2 with an
  introspection-only role; its credentials go to Vault, readable by the
  operator who runs the probe, never by an agent. zitadel-iac is applied by
  its usual pipeline, not by the implementer. — DoD: the PR is merged and
  applied, the Vault path is recorded in the runbook (path only, no value).
  Until it exists, task 1 runs the discovery and keys probes and records
  introspection as pending; tasks 3 onward wait for the introspection result.
- [ ] 1. Read-only probe of ZITADEL host/instance behaviour, run by the lead
  or the owner, not by the implementer agent. No agent reads a Secret value.
  Port-forward `svc/zitadel` in namespace `zitadel` (8080). Curl
  `/.well-known/openid-configuration` and `/oauth/v2/keys`, and
  `/oauth/v2/introspect` with the dedicated introspection-only probe client
  from design §2, for each header variant:
  none; `x-zitadel-instance-host: auth.mctl.ai`; plus
  `x-zitadel-public-host: auth.mctl.ai`; `Host: auth.mctl.ai` +
  `X-Forwarded-Proto: https`. Also confirm the chart's API Service name and
  port from the rendered `zitadel` Application. — DoD: results recorded in
  `docs/runbooks/zitadel-internal-endpoint.md`. The minimal header set is
  named whose discovery document is byte-identical to
  `https://auth.mctl.ai/.well-known/openid-configuration` and whose
  introspection `iss` is `https://auth.mctl.ai`. If no variant matches, stop:
  no further task proceeds.
- [ ] 2. Caller inventory (depends on 1). Start from the C1-C11 table in
  design.md and extend it with:
  - a code search for `OIDC_ISSUER`, `ZITADEL_ISSUER`, `jwks`, `introspect`,
    `auth.mctl.ai` in mctl-api, mctl-glovo, mctl-portal, mctl-telegram,
    mctl-alice and mctl-support;
  - for every caller, cited evidence (library docs or source line) for two
    capabilities: a fetch URL separate from the issuer, and trusting an extra
    CA without replacing the public roots or disabling verification; plus the
    library's key-cache lifetime. "Unknown" is not a final value;
  - the #3144 Cloudflare GraphQL query filtered to the cluster egress and host
    `auth.mctl.ai`, by path, as the before baseline.

  — DoD: the runbook table lists every caller with its decision (switch /
  exception + reason / needs code change + linked issue). Exceptions are
  added to the #3284 allowlist if it exists, otherwise kept in the runbook
  table.
- [ ] 3. Add the internal endpoint (depends on 1). PR adding
  `platform-gitops/infra-components/identity/zitadel/internal-ca.yaml`
  (namespaced selfSigned Issuer, CA Certificate, CA Issuer, leaf Certificate
  `auth-internal-tls` for `auth-internal.zitadel.svc.cluster.local` only) and
  the CA distribution chosen in design §1 (trust-manager `Bundle` or
  per-namespace ConfigMap, decision recorded in the runbook), and
  `platform-gitops/infra-components/identity/zitadel/internal-proxy.yaml`:
  - ConfigMap with the NGINX config: header set from task 1, strip
    client-supplied `x-zitadel-*`, exact-path allowlist for discovery, keys,
    token, introspect and userinfo, 404 otherwise;
  - Deployment `zitadel-internal-proxy` (pinned by digest, non-root,
    read-only root FS) with the certificate-reload mechanism chosen in
    design §1, recorded in the runbook: either a proxy that watches its
    certificate files natively (for example Envoy with file-based SDS), or
    nginx-unprivileged plus an in-pod sidecar that runs `nginx -s reload`
    when the mounted Secret changes (`shareProcessNamespace: true`). NGINX
    alone does not pick up a renewed leaf;
  - TLS listener only, on 8443, serving `auth-internal-tls`; no plaintext
    listener;
  - ClusterIP Service `auth-internal:8443`.

  In `networkpolicy.yaml`: add the proxy to `allow-zitadel-http`, add
  `allow-auth-internal-ingress` with an empty caller list, and add proxy
  egress (DNS + zitadel :8080). — DoD: `validate-manifests.yml` and
  `reserved-hosts` green; after sync, the task 1 diff run through the proxy
  (port-forward `svc/auth-internal`, curl `--cacert` with the internal CA and
  `--resolve` to the Service name, never `-k`) is empty; `/oauth/v2/authorize`,
  `/ui/v2/login` and `/debug/metrics` return 404 through the proxy; a plain
  HTTP connection to the Service is refused.
- [ ] 4. Monitoring for the internal endpoint (depends on 3).
  - **Probes**, next to `infra-components/observability/blackbox/vmprobes.yaml`:
    - a blackbox probe of `https://auth-internal.zitadel.svc.cluster.local:8443/.well-known/openid-configuration`, through a module that verifies the certificate against the internal CA (no `insecure_skip_verify`) and checks the body for the public issuer;
    - a probe of the served leaf certificate's expiry.
  - **Alerts** in `vm-rules/zitadel-alerts.yaml`: endpoint down, and expiry less than 14 days away. Add unit tests in `vm-rules/tests/zitadel-alerts_test.yaml`.
  - **CA for the probe.** The probe runs in `monitoring`, so this task also distributes the internal CA certificate to `monitoring`, with the same mechanism as for callers. Mount it into blackbox-exporter for that module only; the other modules keep the public roots. Admit `monitoring` in `allow-auth-internal-ingress`.
  - **Reload test.** Force a renewal (`cmctl renew`, or a short duration on a test Certificate) and confirm that the proxy serves the new serial without a manual restart.
  - **DoD:**
    - the probe is up through verified TLS;
    - the alert tests pass;
    - a forced renewal is picked up without a restart.
- [ ] 5. Switch C1, the mctl-glovo control JWKS (depends on 3, 4). First
  confirm in the mctl-glovo repo that the JWKS fetcher verifies TLS against a
  mounted combined bundle (public roots plus the internal CA) and passes T7.
  Then, in one PR, mount the bundle and change `GLOVO_C2_CONTROL_JWKS_URL` in
  `bootstrap/templates/mctl-platform/mctl-glovo.yaml` to
  `https://auth-internal.zitadel.svc.cluster.local:8443/oauth/v2/keys`. Leave
  `GLOVO_C2_CONTROL_ISSUER` unchanged. Add egress from `mctl-glovo` to the
  proxy and add `mctl-glovo` to `allow-auth-internal-ingress`. — DoD: the PR
  body carries the rollback note and the before/after T1-T5 results; no JWKS
  request from glovo in the Cloudflare query after 24h; T7 and T8 results
  from the mctl-glovo repo are linked.
- [ ] 6. Record the transport decision (depends on 2). The owner amendment of
  2026-12-06 already decided it: TLS with a verified peer for every caller
  and path, no plaintext, no disabled verification, no DNS override. Record
  it in the runbook together with the remaining plain leg (proxy to ZITADEL
  :8080, the same leg the public route uses) and the existing zitadel-iac
  plaintext debt, filed as its own issue. — DoD: runbook section written,
  debt issue linked. Tasks 7 and 8 need each caller's CA-trust evidence
  from task 2, not a further owner answer.
- [ ] 7. Switch C5 Grafana token/userinfo (depends on 3, 4, 6; task 4
  distributes the internal CA to `monitoring` and admits it in
  `allow-auth-internal-ingress`). In
  `bootstrap/templates/observability/monitoring.yaml`, `token_url` and
  `api_url` move to the internal HTTPS URL, Grafana trusts the internal CA
  without disabling verification, and `auth_url` stays public. Add
  monitoring namespace egress if a policy restricts it. — DoD: Grafana SSO
  login works for an admin and is refused for a non-admin; T1-T5 green;
  T7 green for Grafana (a wrong CA or a wrong name on the internal endpoint
  makes the token exchange fail, never silently fall back); rollback note
  in the PR.
- [ ] 8. Cross-repo follow-ups (depends on 2). Open issues in:
  - mctl-glovo: optional `ZITADEL_TOKEN_URL` for `token-refresher` (C2, C3);
    the assertion `aud` stays the issuer;
  - mctl-api: separate JWKS/token URL for the ZITADEL upstream (C4);
  - mctl-portal: oidcProvider JWKS/token URL (C7).

  Each gitops switch follows its release as its own PR, over the TLS
  endpoint only, with T7 and T8 evidence from that repo.
  — DoD: issues linked from the runbook inventory.
- [ ] 9. Document (depends on 3). Write
  `docs/runbooks/zitadel-internal-endpoint.md` (probe, inventory,
  exceptions, regression checklist, per-caller rollback). Link it from
  `docs/runbooks/zitadel.md`, from CLAUDE.md "Secrets Management", and from
  the ZITADEL upgrade notes, so that the probe is re-run on every image bump.
  — DoD: links present.

## Tests

- [ ] T1. Issuer invariance: `issuer` in the public discovery and in the
  discovery fetched through `auth-internal` both equal `https://auth.mctl.ai`,
  and the documents are byte-identical. Run before and after every switch and
  after every ZITADEL upgrade.
- [ ] T2. MCP connector OAuth regression against mctl-api (claude.ai or a
  scripted client): discovery, DCR and CIMD registration, authorize, token,
  refresh all succeed. Run before and after every switch.
- [ ] T3. Positive validation in the switched resource server: a valid
  ZITADEL token is accepted (for C1, a C2 control call from mctl-api
  succeeds).
- [ ] T4. Negative validation: a token with `iss` not equal to
  `https://auth.mctl.ai`, a token with a wrong `aud`, an expired token, and a
  token signed by a key absent from the JWKS, are all rejected by the
  switched resource server.
- [ ] T7. TLS peer identity (in the caller's repo or a contained test pod,
  against a stub): a JWKS or token endpoint serving a certificate from
  another CA, or for a name other than
  `auth-internal.zitadel.svc.cluster.local`, is refused, and the caller does
  not fall back to the public URL. Public hosts the caller still calls keep
  verifying against the public roots.
- [ ] T8. JWKS unavailable and key rotation (against a stub TLS JWKS server,
  never by breaking production): with the JWKS unreachable, a token whose key
  is not cached is rejected; after the stub rotates, the new key is fetched
  and accepted, and a token signed with the removed key is rejected.
- [ ] T5. Path allowlist and isolation: through `auth-internal`,
  `/oauth/v2/authorize`, `/ui/v2/login`, `/ui/console` and `/debug/metrics`
  return 404. A request carrying a forged `x-zitadel-instance-host` still
  resolves the MCTL instance. A pod in a non-admitted namespace cannot
  connect. A plain HTTP request to the Service is refused.
- [ ] T6. Edge independence: the #3144 Cloudflare GraphQL query, filtered to
  cluster egress addresses and host `auth.mctl.ai`, shows no requests for the
  switched caller's paths over 24h after its switch.

## Rollback

- **Per caller:** revert that caller's PR, which restores the public URL
  value, e.g. `GLOVO_C2_CONTROL_JWKS_URL=https://auth.mctl.ai/oauth/v2/keys`.
  Public 443 egress is kept during the rollback window, so the revert works
  immediately after Argo CD sync. The issuer was never changed, so issued
  tokens stay valid either way.
- **Internal endpoint:** first revert all caller switches. Then delete
  `internal-proxy.yaml` and its NetworkPolicy additions in one PR. ZITADEL
  itself and the public `auth.mctl.ai` route are never modified by this
  proposal, so they need no rollback.
- **Emergency:** scale `zitadel-internal-proxy` to 0. Switched JWKS callers
  fall back to cached keys and then fail visibly, at which point the
  per-caller revert above applies.
