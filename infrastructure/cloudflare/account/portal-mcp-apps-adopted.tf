# The portal member applications that predate portal-mcp-apps.tf: `tg` and
# `api`, and until 2027-01-01 `seerrsense`, removed when that service was
# stopped. Each is the third object of a portal member
# (see the header of portal-mcp-apps.tf) -- an Access application of type
# `mcp` whose destination is the server via the portal at mcp.mctl.ai.
#
# They were created by hand in the dashboard on 2026-09-10 and stayed
# unmanaged, so a dashboard edit to them was invisible to cloudflare-drift.
# They are adopted here under mctlhq/mctl-gitops#1416 (refs #1092), import
# only: every field below is the live value, read on 2026-09-27 from
# GET /accounts/{account_id}/access/apps/{id}, and nothing is harmonised with
# the siblings in portal-mcp-apps.tf. In particular:
#
#   - session_duration is the dashboard default 24h, not the siblings' 8760h.
#     Raising it is a behaviour change with its own plan, not part of an
#     adoption.
#   - The dashboard stored `enable_binding_cookie = false` and
#     `options_preflight_bypass = false` on these objects, but the provider
#     refuses both on `type = "mcp"` (unlike mcp_portal in portal-app.tf), so
#     they cannot be written here, and leaving them out plans `false -> null`
#     on import. `ignore_changes` keeps the adoption a pure import; both are
#     meaningless on an mcp application, and the siblings created by
#     OpenTofu hold null for them.
#   - `allowed_idps` is left out: the live `[]` reads back as null, and
#     writing `[]` plans `+ allowed_idps = []`.
#
# `oauth_configuration` is unset, as it is live.
#
# Policies. Each application has one policy of its own, "Phase 0 pilot users"
# (allow; include the two pilot users; no exclude, no require), plus the
# shared ZITADEL policy at precedence 2 (portal-zitadel.tf). The pilot
# policies are app-scoped (`reusable: false`) and are
# absent from GET /accounts/{account_id}/access/policies, so there is no
# standalone cloudflare_zero_trust_access_policy to import: each is referenced
# by its id, as mcp_portal references 5f0102c7-... in portal-app.tf. Writing
# them inline instead would make the provider rewrite each policy as part of
# the import.
#
# Ids are literal rather than looked up: a data source over this root's
# read-only plan identity returned an empty list instead of an error once
# already (projects-mcp.tf). They identify objects in this account and are
# not secrets.
locals {
  adopted_member_apps = {
    tg = {
      app_id    = "3a41c8db-a877-46af-bd3d-752fab0117a5"
      policy_id = "d8cf354f-7f2d-4111-a19c-8585ff1b77fb"
    }
    api = {
      app_id    = "a6f30a66-f0eb-4241-84e8-b5c80be81abd"
      policy_id = "eb2997ba-d5ea-4f52-8d2c-0f1838a732ce"
    }
  }
}

import {
  to = cloudflare_zero_trust_access_application.portal_member_tg
  id = "accounts/${var.account_id}/${local.adopted_member_apps.tg.app_id}"
}

resource "cloudflare_zero_trust_access_application" "portal_member_tg" {
  account_id = var.account_id
  name       = "MCP server: tg (via portal mcp.mctl.ai)"
  type       = "mcp"

  destinations = [
    {
      type          = "via_mcp_server_portal"
      mcp_server_id = "tg"
    },
  ]

  auto_redirect_to_identity = false

  session_duration = "24h"

  policies = [
    {
      id         = local.adopted_member_apps.tg.policy_id
      precedence = 1
    },
    {
      id         = cloudflare_zero_trust_access_policy.zitadel_access_role.id
      precedence = 2
    },
  ]

  lifecycle {
    ignore_changes = [enable_binding_cookie, options_preflight_bypass]
  }
}

import {
  to = cloudflare_zero_trust_access_application.portal_member_api
  id = "accounts/${var.account_id}/${local.adopted_member_apps.api.app_id}"
}

resource "cloudflare_zero_trust_access_application" "portal_member_api" {
  account_id = var.account_id
  name       = "MCP server: api (via portal mcp.mctl.ai)"
  type       = "mcp"

  destinations = [
    {
      type          = "via_mcp_server_portal"
      mcp_server_id = "api"
    },
  ]

  auto_redirect_to_identity = false

  session_duration = "24h"

  policies = [
    {
      id         = local.adopted_member_apps.api.policy_id
      precedence = 1
    },
    {
      id         = cloudflare_zero_trust_access_policy.zitadel_access_role.id
      precedence = 2
    },
  ]

  lifecycle {
    ignore_changes = [enable_binding_cookie, options_preflight_bypass]
  }
}
