# Tasks: issue-3282-feat-identity-route-server-side-oidc-cal

- [ ] 1. Read-only probe of ZITADEL host/instance behaviour. Port-forward
  `svc/zitadel` in namespace `zitadel` (8080). Curl
  `/.well-known/openid-configuration`, `/oauth/v2/keys` and
  `/oauth/v2/introspect` (with a throwaway token) for each header variant:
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
  - the #3144 Cloudflare GraphQL query filtered to the cluster egress and host
    `auth.mctl.ai`, by path, as the before baseline.

  — DoD: the runbook table lists every caller with its decision (switch /
  exception + reason / needs code change + linked issue). Exceptions are
  added to the #3284 allowlist if it exists, otherwise kept in the runbook
  table.
- [ ] 3. Add the internal endpoint (depends on 1). PR adding
  `platform-gitops/infra-components/identity/zitadel/internal-proxy.yaml`:
  - ConfigMap with the NGINX config: header set from task 1, strip
    client-supplied `x-zitadel-*`, exact-path allowlist for discovery, keys,
    token, introspect and userinfo, 404 otherwise;
  - Deployment `zitadel-internal-proxy` (nginx-unprivileged pinned by digest,
    non-root, read-only root FS);
  - ClusterIP Service `auth-internal:8080`.

  In `networkpolicy.yaml`: add the proxy to `allow-zitadel-http`, add
  `allow-auth-internal-ingress` with an empty caller list, and add proxy
  egress (DNS + zitadel :8080). — DoD: `validate-manifests.yml` and
  `reserved-hosts` green; after sync, the task 1 diff run through the proxy
  (port-forward `svc/auth-internal`) is empty; `/oauth/v2/authorize`,
  `/ui/v2/login` and `/debug/metrics` return 404 through the proxy.
- [ ] 4. Monitoring for the internal endpoint (depends on 3). Add a blackbox
  probe of `http://auth-internal.zitadel.svc.cluster.local:8080/.well-known/openid-configuration`
  next to `infra-components/observability/blackbox/vmprobes.yaml`, plus an
  alert in `vm-rules/zitadel-alerts.yaml` with a unit test in
  `vm-rules/tests/zitadel-alerts_test.yaml`. Admit the monitoring namespace
  in `allow-auth-internal-ingress`. — DoD: probe up, alert test passes.
- [ ] 5. Switch C1, the mctl-glovo control JWKS (depends on 3, 4). First
  confirm in the mctl-glovo repo that the JWKS fetcher accepts an `http://`
  URL. Then, in one PR, change `GLOVO_C2_CONTROL_JWKS_URL` in
  `bootstrap/templates/mctl-platform/mctl-glovo.yaml` to
  `http://auth-internal.zitadel.svc.cluster.local:8080/oauth/v2/keys`. Leave
  `GLOVO_C2_CONTROL_ISSUER` unchanged. Add egress from `mctl-glovo` to the
  proxy and add `mctl-glovo` to `allow-auth-internal-ingress`. — DoD: the PR
  body carries the rollback note and the before/after T1-T5 results; no JWKS
  request from glovo in the Cloudflare query after 24h.
- [ ] 6. Record the plaintext decision (depends on 2). Ask the owner, on the
  issue, whether token/introspection traffic over in-cluster HTTP is
  acceptable, or whether CNI encryption must be confirmed first. — DoD: the
  decision is recorded in the runbook. Tasks 7 and 8 only proceed on "yes".
- [ ] 7. Switch C5 Grafana token/userinfo (depends on 3, 6). In
  `bootstrap/templates/observability/monitoring.yaml`, `token_url` and
  `api_url` move to the internal URL and `auth_url` stays public. Add
  monitoring namespace egress if a policy restricts it. — DoD: Grafana SSO
  login works for an admin and is refused for a non-admin; T1-T5 green;
  rollback note in the PR.
- [ ] 8. Cross-repo follow-ups (depends on 2). Open issues in:
  - mctl-glovo: optional `ZITADEL_TOKEN_URL` for `token-refresher` (C2, C3);
    the assertion `aud` stays the issuer;
  - mctl-api: separate JWKS/token URL for the ZITADEL upstream (C4);
  - mctl-portal: oidcProvider JWKS/token URL (C7).

  Each gitops switch follows its release as its own PR, gated on task 6.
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
  `https://auth.mctl.ai`, and a token signed by a key absent from the JWKS,
  are both rejected by the switched resource server.
- [ ] T5. Path allowlist and isolation: through `auth-internal`,
  `/oauth/v2/authorize`, `/ui/v2/login`, `/ui/console` and `/debug/metrics`
  return 404. A request carrying a forged `x-zitadel-instance-host` still
  resolves the MCTL instance. A pod in a non-admitted namespace cannot
  connect.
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
