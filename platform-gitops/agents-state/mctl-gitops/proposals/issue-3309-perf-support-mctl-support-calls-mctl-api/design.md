# Design: issue-3309-perf-support-mctl-support-calls-mctl-api

## Current state
- `platform-gitops/services/admins/mctl-support/values.yaml` (chart
  `base-service`), `env:` block:
  - `:85` `SUPPORT_PUBLIC_URL: https://support.mctl.ai` (own public URL)
  - `:86` `MCTL_API_URL: https://api.mctl.ai` (transport for REST and MCP)
  - `:87` `MCTL_AUTH_ISSUER: https://api.mctl.ai` (identifier)
  - `:100` comment naming `https://support.mctl.ai` (audience enforcement)
  - `:75-78` comment: egress from this pod is not limited by NetworkPolicy
    (`allow-mctl-services-internet-egress`).
- Client side (mctl-support `f16c86589`, from the issue and runbook row M12,
  not in this repo): `config.py:310` reads `MCTL_API_URL` with default
  `https://api.mctl.ai` and no https check; `__main__.py:32` builds
  `HttpMctlApi(config.mctl_api_url)`; `app.py:87` and
  `agent/mcp_client.py:42` build the MCP client on `<MCTL_API_URL>/mcp`.
  `agent_card.py:34,77-81` only advertises `MCTL_AUTH_ISSUER`.
- mctl-api is the Application `admins-mctl-api`
  (`platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml`), an
  external chart from the mctl-api repo pinned at `ddb6f57e`, `releaseName:
  mctl-api`, destination namespace `mctl-api` (`:1075`). The Service carries
  Traefik sticky-cookie annotations (`:34-39`), irrelevant here because MCP is
  stateless (runbook line 179).
- Existing in-cluster callers already use the Service:
  `platform-gitops/argo-workflows/config/mctl-platform-config.yaml:34`
  (`http://mctl-api.mctl-api.svc.cluster.local:8080`),
  `cwft-global-workflow-completion-hook.yaml:98`, `wft-delete-tenant-safe.yaml:172,211`;
  mctl-agent uses the short form `http://mctl-api.mctl-api.svc:8080`
  (`bootstrap/templates/mctl-platform/mctl-agent.yaml:42`).
- `platform-gitops/bootstrap/templates/mctl-platform/mctl-api-netpol.yaml`:
  `allow-mctl-api-ingress` admits, among others, the whole `admins` namespace
  (`:47-53`), with a comment that mctl-agent and the agents worker need it.
- Runbook `docs/runbooks/in-cluster-service-discovery.md`: row M12 (`:214`)
  says "migrate in PR E"; the `api.mctl.ai` edge-controls line (`:179`) finds
  no blocker (path allowlist only exposes `/metrics` additionally, clusterOnly;
  Host only selects the reserved Connect host; rate limits per principal;
  XFF trusted only from Traefik). Section 7 (`:279`) lists PR E as depending
  only on the runbook.
- `platform-gitops/governance/` currently holds no
  `public-endpoint-dependencies.yaml` (#3305 not landed at `0053444`).

Deployed state checked:
- `mctl_get_service_config(admins, mctl-support)`: base-service, image
  `0.4.1`, host `support.mctl.ai`, port 8080, has database. Env is not
  returned by this tool, so the deployed `MCTL_API_URL` was not observed
  directly.
- `$MCTL_GITOPS_ROOT/services/admins/mctl-support/values.yaml`: identical to
  the clone (diff empty), so `:86` is `https://api.mctl.ai` in the deployed
  gitops source.
- The rendered mctl-api Service name could not be observed: the chart is
  external and `helm` was not available in this run. See Open questions.

## Proposed solution
1. In `services/admins/mctl-support/values.yaml`, change `:86` to
   `MCTL_API_URL: http://mctl-api.mctl-api.svc.cluster.local:8080`, using the
   FQDN form already used by `mctl-platform-config.yaml:34`. The value is
   quoted: the file notes (`:64-66`) that the deploy tooling's yq rewrite has
   stripped colon-bearing env values, and `NEBIUS_BASE_URL` is quoted for that
   reason.
2. Above it, a comment: `MCTL_API_URL` is internal transport for the REST and
   MCP clients (mctl-api Service, plaintext under the 2026-12-06 owner
   decision, runbook row M12, #3279); `MCTL_AUTH_ISSUER` stays
   `https://api.mctl.ai` because mctl-support only advertises it in its agent
   card (`agent_card.py:34,77-81@f16c86589`) and never fetches it. Rollback:
   set back to `https://api.mctl.ai`.
3. No NetworkPolicy change: `admins` is already admitted. The pod's egress is
   already unrestricted (`allow-mctl-services-internet-egress`), so no egress
   rule is needed either.
4. Update runbook row M12 to "migrated in PR E (#3309)"; the Cloudflare
   before/after counts are filled in by the lead.
5. If #3305 has landed: remove the `MCTL_API_URL` pending-migration entry for
   this file and reclassify `MCTL_AUTH_ISSUER` as `oidc-issuer`.

Why this way: the client already derives both REST and MCP from one base URL,
so a single value moves all transport; the server treats any non-Connect Host
as `api.mctl.ai` and authenticates by token, so no server change is needed.

## Alternatives
- **Short name `http://mctl-api.mctl-api.svc:8080`** (as mctl-agent uses):
  works, but the issue and the runbook name the FQDN, and the follow-up code
  guard will allow http only for `*.svc.cluster.local`. Dropped.
- **Keep the public URL and do nothing**: keeps the edge round trip and the
  dependency on Cloudflare for an intra-cluster call, contrary to #3279. Dropped.
- **Narrow `allow-mctl-api-ingress` to the mctl-support pods at the same time**:
  would break mctl-agent and the agents worker, which rely on the namespace
  admit; out of scope per the issue. Dropped; the T2 gap is recorded instead.

## Platform impact
- Migration: values-only; Argo CD rolls the two replicas one at a time
  (`maxUnavailable: 0`), no downtime expected.
- Backward compatibility: no API or token change; the issuer and audience are
  unchanged.
- Resources: none; fewer external requests.
- Risks and mitigations:
  - Wrong Service name or port -> every support task fails. Mitigation:
    confirm the name from the rendered chart or the existing in-repo callers;
    the lead runs the end-to-end check after merge; revert is one line.
  - Plaintext tokens on the pod network: accepted by the owner decision; the
    same tokens already cross Traefik -> mctl-api in plain HTTP.
  - Any pod in `admins` can reach mctl-api (known T2 gap, pre-existing).
  - Per-IP limits do not apply on the direct path, but the authenticated
    routes limit per principal, so behavior is unchanged.
  - Empty value would fail with no public fallback (fail closed); the render
    check guarantees a non-empty value.
