# grafana-mcp.mctl.ai — a read-only Grafana MCP server (grafana/mcp-grafana), reached
# through the MCP portal at mcp.mctl.ai. Same shape as argocd.mctl.ai (argocd-mcp.tf):
# Cloudflare Access is the OAuth authorization server for the application, and the
# origin verifies the `Cf-Access-Jwt-Assertion` Access forwards, against
# https://mbank.cloudflareaccess.com/cdn-cgi/access/certs with this application's
# `aud`. Upstream mcp-grafana cannot verify that assertion itself, so an Envoy in the
# same pod does it before anything reaches the server
# (platform-gitops/services/labs/grafana-mcp/values.yaml).
#
# Why not grafana.mctl.ai with a token: the public Grafana Ingress strips
# Authorization (docs/runbooks/grafana-iac.md), so a service-account token sent from
# outside never reaches Grafana. The server runs in-cluster instead and talks to the
# Grafana Service directly.
#
# An ADMIN surface, like argocd: it can read every datasource the Main Org has
# (Loki logs of every namespace, VictoriaMetrics), so
#   - ZITADEL only, through the reusable zitadel_access_role policy (platform
#     admins). No Google, no one-time PIN;
#   - only the portal and the Cloudflare dashboard (which completes the first
#     upstream login) may register as OAuth clients. Nobody adds this as a direct
#     connector.
#
# Terraform cannot do the next step. After the apply an admin completes the
# upstream OAuth login once from the dashboard ("Authenticate server"); the server
# sits in `waiting` until then (infrastructure/cloudflare/portal/mcp-servers.tf).
# The full sequence is docs/runbooks/grafana-mcp.md.
resource "cloudflare_zero_trust_access_application" "grafana_mcp" {
  account_id = var.account_id
  name       = "Grafana MCP (grafana-mcp.mctl.ai)"
  type       = "self_hosted"

  domain = "grafana-mcp.mctl.ai"
  destinations = [
    {
      type = "public"
      uri  = "grafana-mcp.mctl.ai"
    },
  ]

  # No DNS record is needed: `A *.mctl.ai` is proxied and already resolves this host
  # to the cluster origin (zones/mctl-ai/dns.tf), which is what puts Access in front.
  allowed_idps = [
    cloudflare_zero_trust_access_identity_provider.zitadel.id,
  ]

  auto_redirect_to_identity = false
  app_launcher_visible      = false
  session_duration          = "8760h"

  oauth_configuration = {
    enabled = true
    dynamic_client_registration = {
      enabled = true
      allowed_uris = [
        "https://mcp.mctl.ai/servers-callback",
        "https://dash.cloudflare.com/${var.account_id}/one/access-controls/ai-controls/mcp-server/oauth-callback/grafana",
        # The callback Cloudflare uses for an admin's "Authenticate server" on
        # servers registered since 2026-12-15, shared by all accounts; the
        # dashboard URI above is its fallback. Without it the login ends at Access with "Redirect URI not
        # allowed by application configuration" (seen on 2026-12-23).
        # https://developers.cloudflare.com/cloudflare-one/access-controls/ai-controls/mcp-portals/
        "https://oauth-callbacks.cloudflareaccess.com/cdn-cgi/access/outbound-oauth-callback",
      ]
      allow_any_on_loopback  = false
      allow_any_on_localhost = false
    }
    grant = {
      access_token_lifetime = "1h"
      session_duration      = "8760h"
    }
  }

  policies = [
    {
      id         = cloudflare_zero_trust_access_policy.zitadel_access_role.id
      precedence = 1
    },
  ]
}

output "grafana_mcp_aud" {
  description = "The JWT audience for grafana-mcp's Envoy (platform-gitops/services/labs/grafana-mcp/values.yaml, envoy.yaml audiences)."
  value       = cloudflare_zero_trust_access_application.grafana_mcp.aud
}
