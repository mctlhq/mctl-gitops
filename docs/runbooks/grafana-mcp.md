# Grafana MCP (grafana-mcp.mctl.ai)

A read-only MCP server over Grafana, for logs (Loki) and metrics
(VictoriaMetrics) of the whole platform, reached through the owner's MCP portal
at mcp.mctl.ai. It answers questions such as "did client X register in the last
week" with one tool call instead of a browser session.

| Piece | Where |
| --- | --- |
| Service (envoy + mcp-grafana) | `platform-gitops/services/labs/grafana-mcp/values.yaml` |
| Grafana identity (Viewer service account `grafana-mcp`) | `platform-gitops/helm-charts/grafana-iac/iac/service_accounts.tf` |
| Grafana admits the pod on :3000 | `platform-gitops/infra-components/observability/grafana-access/networkpolicy.yaml` |
| Access application (OAuth for the origin) | `infrastructure/cloudflare/account/grafana-mcp.tf` |
| Portal member and upstream server | `infrastructure/cloudflare/account/portal-mcp-apps.tf`, `infrastructure/cloudflare/portal/mcp-servers.tf` |

## Why it is shaped like this

- **Not a token against grafana.mctl.ai.** The public Grafana Ingress strips
  `Authorization` (`docs/runbooks/grafana-iac.md`), so a service-account token
  sent from outside never reaches Grafana. The server runs in-cluster and calls
  `http://monitoring-grafana.monitoring.svc.cluster.local`.
- **Envoy in front of mcp-grafana.** Cloudflare Access is the OAuth
  authorization server (same as argocd-mcp), and the origin must verify the
  `Cf-Access-Jwt-Assertion` it forwards. Upstream mcp-grafana cannot, so the
  pod's main container is an Envoy whose `jwt_authn` filter checks the
  assertion (issuer `https://mbank.cloudflareaccess.com`, the team's JWKS, this
  application's AUD) and answers 401 otherwise. mcp-grafana listens on
  `127.0.0.1:8000` only. `/healthz` is the one route without an assertion.
- **Read-only twice.** mcp-grafana runs with `--disable-write`, and its Grafana
  identity is a Viewer, so even a tool that slipped through could not write.
- **Admin surface.** Viewer can query every datasource of the Main Org,
  including Loki logs of every namespace. Access admits ZITADEL holders of the
  `access` role only, and only the portal and the Cloudflare dashboard may
  register as OAuth clients.

## Turning it on (once, in order)

1. Merge the PR. grafana-iac creates the `grafana-mcp` service account on its
   next run. Until step 3 the Vault path is empty, so the ExternalSecret
   cannot sync, the mcp-grafana container stays in
   `CreateContainerConfigError`, `/healthz` (which Envoy forwards to it)
   fails, and `labs-grafana-mcp` shows Degraded in Argo CD. That is expected
   and serves nothing: the Envoy refuses every MCP request anyway, because the
   AUD is still a placeholder until step 4.
2. `tofu apply` in `infrastructure/cloudflare/account` and
   `infrastructure/cloudflare/portal`. Read the AUD:
   `tofu -chdir=infrastructure/cloudflare/account output -raw grafana_mcp_aud`.
3. Token. In Grafana (Administration → Users and access → Service accounts →
   `grafana-mcp` → Add service account token, no expiry or a dated one you
   track), then store it without echoing it:
   `vault kv put secret/teams/labs/grafana-mcp GRAFANA_SERVICE_ACCOUNT_TOKEN=-`
   (paste, then Ctrl-D). The ExternalSecret syncs it within its refresh interval.
4. PR: replace `SET-AFTER-APPLY-terraform-output-grafana_mcp_aud` in
   `values.yaml` (envoy.yaml `audiences`) with the AUD from step 2.
5. Cloudflare dashboard → AI controls → MCP servers → `grafana` →
   Authenticate server, from the owner address. The server leaves `waiting`
   and its catalogue syncs.
6. PR: add `grafana` to `infrastructure/cloudflare/portal/allowlists`
   (mapping.json, catalogue.json, baseline.json), as for argocd
   (mctlhq/mctl-gitops#2965).

## Checks

- Gate closed without an assertion:
  `curl -s -o /dev/null -w '%{http_code}' -X POST https://grafana-mcp.mctl.ai/mcp`
  is 302/401 from Access (no session), never 200.
- Pod side: `kubectl -n labs logs deploy/labs-grafana-mcp-base-service -c mcp-grafana`
  shows `Starting MCP server` on `127.0.0.1:8000` and no `SECURITY:` warning
  (that warning means it was bound to a non-loopback address).
- Envoy JWKS fetch: a request with a forged but well-formed JWT answers
  `Jwt verification fails`, not `Jwks remote fetch is failed`.

## Rollback

- Stop serving: delete `platform-gitops/services/labs/grafana-mcp/`. Grafana's
  NetworkPolicy rule then admits a pod that no longer exists; remove it in the
  same PR.
- Revoke the identity: delete `grafana_service_account.grafana_mcp` and list
  its address in grafana-iac's `allowedDeletes` (the guard refuses deletes
  otherwise); every token of the account goes with it.
- Portal: remove the server, the portal member application and the Access
  application in their roots.
