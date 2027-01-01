# stream.mctl.ai: the media server at home and its MCP extension for ChatGPT
# and Claude. The tunnel and the DNS record belong to mashkovd/mac-mini-infra
# (see the ownership table in ../README.md); only the Access objects live here.
#
# Access takes the most specific path, so there are two applications:
#
#   stream.mctl.ai                         MCTL sign-in, platform admins only
#   stream.mctl.ai/extensions/mcp          open, see below
#   stream.mctl.ai/extensions/mcp/account  MCTL sign-in again
#   stream.mctl.ai/.well-known             open, the tunnel answers 404 itself
#
# Apply this BEFORE a tunnel change that sends more paths to the server, so
# nothing is ever open without it.
resource "cloudflare_zero_trust_access_application" "stream_sign_in" {
  account_id = var.account_id
  name       = "stream (media server at home)"
  type       = "self_hosted"
  domain     = "stream.mctl.ai"

  # /extensions/mcp/account is the page on which a chat is allowed or
  # disconnected. A person opens it in a browser, so it is gated, although the
  # path above it is open. One application, so one sign-in serves both.
  destinations = [
    {
      type = "public"
      uri  = "stream.mctl.ai"
    },
    {
      type = "public"
      uri  = "stream.mctl.ai/extensions/mcp/account"
    },
  ]

  allowed_idps               = [cloudflare_zero_trust_access_identity_provider.zitadel.id]
  app_launcher_visible       = true
  auto_redirect_to_identity  = true
  session_duration           = "24h"
  enable_binding_cookie      = false
  http_only_cookie_attribute = true
  options_preflight_bypass   = false

  # Platform admins only: ZITADEL hands Access nobody else (portal-zitadel.tf).
  # The media server signs in with the same MCTL account and narrows it to one
  # person (zitadel-iac iac/streamline-home.tf), so it is one sign-in for both.
  policies = [
    { id = cloudflare_zero_trust_access_policy.zitadel_access_role.id, precedence = 1 },
  ]
}

# The chats call the extension from their own servers, without a browser, so
# Access cannot stand in front of it: it is an OAuth server of its own and
# answers 401 without a token. They also look for documents under /.well-known
# at the root first and some give up at a redirect; the tunnel answers 404
# there and never asks the server.
resource "cloudflare_zero_trust_access_application" "stream_mcp" {
  account_id = var.account_id
  name       = "stream MCP (no Access: OAuth of its own)"
  type       = "self_hosted"
  domain     = "stream.mctl.ai/extensions/mcp"

  destinations = [
    {
      type = "public"
      uri  = "stream.mctl.ai/extensions/mcp"
    },
    {
      type = "public"
      uri  = "stream.mctl.ai/.well-known"
    },
  ]

  app_launcher_visible = false
  session_duration     = "24h"

  policies = [
    {
      name       = "everyone (the extension checks tokens itself)"
      decision   = "bypass"
      precedence = 1
      include    = [{ everyone = {} }]
    },
  ]
}
