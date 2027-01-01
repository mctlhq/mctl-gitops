# Access applications and reusable policies created by hand before this root
# existed, adopted so that cloudflare-drift sees them (#1089 decided their
# fate on 2026-09-09; this is the import). Every field is the live value, read
# on 2026-10-10 from GET /accounts/{account_id}/access/apps/{id} and
# /access/policies/{id}. `media` (Seerr) and the service-token policy of
# seerrsense were removed on 2026-12-27, when Seerr was retired.
#
# Out of scope here: the tunnel, DNS records and cache ruleset behind
# jellyfin.mctl.ai belong to mashkovd/mac-mini-infra (see
# the ownership table in ../README.md). Only the Access objects in front of
# them live in this root, and nothing in that repository manages them.
#
# Ids are literal for the reason given in portal-mcp-apps-adopted.tf.

# --- Reusable policies -------------------------------------------------------

# Admits any identity the account's Google provider asserts
# (var.projects_mcp_google_idp_id, declared in projects-mcp.tf). Shared by the
# applications below and the App Launcher. Who that is, is decided by the
# Google provider, not by this policy: the include names a login method,
# not a list of users.
import {
  to = cloudflare_zero_trust_access_policy.google
  id = "${var.account_id}/f4a14417-6d7e-44b8-8b6c-a957b3302e62"
}

resource "cloudflare_zero_trust_access_policy" "google" {
  account_id       = var.account_id
  name             = "google"
  decision         = "allow"
  session_duration = "24h"

  include = [
    { login_method = { id = var.projects_mcp_google_idp_id } },
  ]

  # Stored by the dashboard on creation; meaningless on these self_hosted
  # applications, kept so the import plans no change.
  connection_rules = {
    rdp = {
      allowed_clipboard_local_to_remote_formats = ["text"]
      allowed_clipboard_remote_to_local_formats = ["text"]
    }
  }
}

# --- Applications --------------------------------------------------------------

import {
  to = cloudflare_zero_trust_access_application.jellyfin
  id = "accounts/${var.account_id}/72064444-3c34-4bff-adaf-eb5058a0bafc"
}

resource "cloudflare_zero_trust_access_application" "jellyfin" {
  account_id = var.account_id
  name       = "jellyfin"
  type       = "self_hosted"
  domain     = "jellyfin.mctl.ai"

  destinations = [
    {
      type = "public"
      uri  = "jellyfin.mctl.ai"
    },
  ]

  allowed_idps               = [var.projects_mcp_google_idp_id]
  app_launcher_visible       = true
  auto_redirect_to_identity  = false
  session_duration           = "24h"
  enable_binding_cookie      = false
  http_only_cookie_attribute = false
  options_preflight_bypass   = false

  policies = [
    { id = cloudflare_zero_trust_access_policy.google.id, precedence = 1 },
  ]
}
