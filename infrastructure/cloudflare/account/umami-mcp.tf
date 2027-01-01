# umami-mcp.mctl.ai — the read-only MCP endpoint of Umami, reached through the MCP
# portal at mcp.mctl.ai. Same shape as grafana-mcp.mctl.ai (grafana-mcp.tf): Cloudflare
# Access is the OAuth authorization server, and an Envoy at the origin verifies the
# `Cf-Access-Jwt-Assertion` Access forwards, with this application's `aud`, before
# anything reaches Umami (platform-gitops/services/admins/umami-mcp/values.yaml).
#
# Why not stats.mctl.ai/mcp: that host is behind Backstage forward-auth, which an MCP
# client cannot pass, and exempting /mcp would leave one long-lived API key as the only
# lock on a public endpoint.
#
# It can read the analytics of every site, so
#   - ZITADEL only, through the reusable zitadel_access_role policy (platform
#     admins). No Google, no one-time PIN;
#   - only the portal and the Cloudflare dashboard (which completes the first
#     upstream login) may register as OAuth clients. That is also what makes the
#     portal's tool allowlist binding: there is no direct connector around it.
#
# Terraform cannot do the next step. After the apply an admin completes the
# upstream OAuth login once from the dashboard ("Authenticate server"); the server
# sits in `waiting` until then (infrastructure/cloudflare/portal/mcp-servers.tf).
# The full sequence is docs/runbooks/umami-mcp.md.
resource "cloudflare_zero_trust_access_application" "umami_mcp" {
  account_id = var.account_id
  name       = "Umami MCP (umami-mcp.mctl.ai)"
  type       = "self_hosted"

  domain = "umami-mcp.mctl.ai"
  destinations = [
    {
      type = "public"
      uri  = "umami-mcp.mctl.ai"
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
        "https://dash.cloudflare.com/${var.account_id}/one/access-controls/ai-controls/mcp-server/oauth-callback/umami",
        # Not listed: https://oauth-callbacks.cloudflareaccess.com/cdn-cgi/access/outbound-oauth-callback,
        # which Cloudflare tries first for an admin's "Authenticate server" since
        # 2026-12-15. All Cloudflare accounts share it, so add it only while
        # authenticating this server.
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

output "umami_mcp_aud" {
  description = "The JWT audience for umami-mcp's Envoy (platform-gitops/services/admins/umami-mcp/values.yaml, envoy.yaml audiences)."
  value       = cloudflare_zero_trust_access_application.umami_mcp.aud
}
