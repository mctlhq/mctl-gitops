# stream.mctl.ai: the media server at home and its MCP extension for ChatGPT
# and Claude. The tunnel and the DNS record belong to mashkovd/mac-mini-infra
# (see the ownership table in ../README.md); only the Access object lives here.
#
# The chats call /extensions/mcp from their own servers, without a browser, so
# Access cannot stand in front of it: the extension is an OAuth server of its
# own and answers 401 without a token. What a person opens in a browser can be
# gated, and is: the sign-in of the media server, which otherwise anybody could
# try passwords on, and the page on which a chat is allowed or disconnected.
# The tunnel sends no other path to the media server, so its web interface and
# its API are not public at all.
#
# Apply this BEFORE the tunnel change, so the sign-in is never open without it.
resource "cloudflare_zero_trust_access_application" "stream_sign_in" {
  account_id = var.account_id
  name       = "stream sign-in"
  type       = "self_hosted"
  domain     = "stream.mctl.ai/extensions/mcp/account"

  destinations = [
    {
      type = "public"
      uri  = "stream.mctl.ai/extensions/mcp/account"
    },
    {
      type = "public"
      uri  = "stream.mctl.ai/login"
    },
    {
      type = "public"
      uri  = "stream.mctl.ai/auth"
    },
  ]

  allowed_idps               = [var.projects_mcp_google_idp_id]
  app_launcher_visible       = false
  auto_redirect_to_identity  = true
  session_duration           = "24h"
  enable_binding_cookie      = false
  http_only_cookie_attribute = true
  options_preflight_bypass   = false

  # The policy admits any Google account. It keeps password guessing away; who
  # may do what is decided by the account of the media server behind it.
  policies = [
    { id = cloudflare_zero_trust_access_policy.google.id, precedence = 1 },
  ]
}
