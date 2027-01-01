# The Access application that makes `projects` visible to a person in the MCP
# portal at mcp.mctl.ai.
#
# A portal member is three separate objects, and having two of them is not
# visible as a failure anywhere in the two that exist:
#
#   1. the server resource
#      (cloudflare_zero_trust_access_ai_controls_mcp_server.projects, in
#      infrastructure/cloudflare/portal/mcp-servers.tf),
#   2. its membership in the portal's `servers[]` list, with the tool
#      allowlist on it (infrastructure/cloudflare/portal/mcp-portal.tf, built
#      from the allowlist vendored from mctlhq/projects-mcp),
#   3. and THIS: an Access application of type `mcp` whose destination is the
#      server id via the portal. It is what carries the policy deciding which
#      identities the portal may show that server to.
#
# Measured on 2026-09-19, with 1 and 2 both correct — server `ready` /
# `connected` with all 8 tools synced, and a portal `servers[]` holding four
# members with `projects` at 8 of 8 enabled — the portal page still rendered
# "3 enabled servers" for a pilot user, and the portal's own
# `portal_toggle_single_server` answered `not found` for `projects` while
# listing it among the portal's servers in the same message. Both are this
# application being absent: api, tg and seerrsense each have one, created by
# hand through the dashboard on 2026-09-10, and `projects` -- added by
# Terraform and a membership write -- never got one, because neither of those
# two steps creates it.
#
# Root choice: this is an Access application, so it belongs to the root whose
# credential can write one. infrastructure/cloudflare/portal is applied with a
# token scoped to Account -> MCP Portals alone (see that root's versions.tf)
# and cannot create this; CF_APPLY_TOKEN_ACCOUNT, which applies this root,
# already manages cloudflare_zero_trust_access_application.projects_mcp.
#
# The three pre-existing sibling applications (tg, seerrsense, api), created
# by hand on 2026-09-10, are adopted import-only in portal-mcp-apps-adopted.tf
# under mctlhq/mctl-gitops#1416, at their live values.
# The two addresses the "Phase 0 pilot users" policies below admit are
# personal, and this repository is public, so they are not written here.
# They arrive at plan and apply time from the repository secret
# CF_PORTAL_PILOT_EMAILS (a JSON list, in the order the policies have always
# listed them), passed as TF_VAR_portal_pilot_emails by cloudflare-plan.yml,
# cloudflare-apply.yml and cloudflare-drift.yml for this root only.
#
# Fail closed: there is no default. An unset or unreadable secret reaches
# OpenTofu as an empty string, which is not a list, and the plan fails
# instead of planning an empty include that would lock everyone out (or,
# worse, be read as "no restriction"). An empty or malformed list fails the
# validation below. Sensitive, so plans print "(sensitive value)", never an
# address, in a public repository's Actions logs.
#
# The addresses were written inline until 2026-10-04 and remain in git
# history, which is not rewritten.
#
# Why the pilot policies still exist (owner decision, 2026-10-04): since
# mcp.mctl.ai dropped Google (#1610) its door offers ZITADEL and the one-time
# PIN only. A ZITADEL login carries the owner's ZITADEL address and is
# admitted by the shared ZITADEL policy (portal-zitadel.tf), not by these.
# These policies are the break-glass: if ZITADEL is down, the owner signs in
# by one-time PIN with one of these addresses. That only works end to end if
# the portal AND every member application keep a pilot policy, so remove
# them together, and the PIN from the portal's allowed_idps, once ZITADEL is
# no longer a single point of failure.
variable "portal_pilot_emails" {
  description = "Addresses admitted by the Phase 0 pilot policies of the portal member applications."
  type        = list(string)
  sensitive   = true
  nullable    = false

  validation {
    condition = length(var.portal_pilot_emails) > 0 && alltrue([
      for e in var.portal_pilot_emails : can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", e))
    ])
    error_message = "portal_pilot_emails must be a non-empty list of well-formed e-mail addresses (CF_PORTAL_PILOT_EMAILS)."
  }
}

resource "cloudflare_zero_trust_access_application" "portal_member_projects" {
  account_id = var.account_id
  name       = "MCP server: projects (via portal mcp.mctl.ai)"
  type       = "mcp"

  # The field shape is copied from the live `api` application rather than from
  # documentation: GET /accounts/{account_id}/access/apps/{id} on it returns
  # exactly this destination type with the server id, `allowed_idps: []` and
  # `auto_redirect_to_identity: false`. Its session is raised to one year
  # to match the portal's own application (portal-app.tf).
  destinations = [
    {
      type          = "via_mcp_server_portal"
      mcp_server_id = "projects"
    },
  ]

  session_duration = "8760h"

  # Named addresses, deliberately NOT the "any account from the Google
  # provider" policy that projects-mcp.tf uses for projects.mctl.ai itself.
  #
  # Those are two different doors to the same server and they are meant to
  # differ. A customer reaches https://projects.mctl.ai/mcp directly, as their
  # own connector, and is filtered by their grant once inside. The portal is
  # the owner's private aggregate view of all four upstreams at one URL, and
  # its other three members admit these same two addresses under the same
  # policy name. Widening this one to every Google account would hand any
  # signed-in stranger the aggregate, api and tg included -- the portal's own
  # application (mcp_portal, mcp.mctl.ai) would still refuse them, so it would
  # be a wider grant than it looks, sitting behind a narrower one.
  policies = [
    {
      name       = "Phase 0 pilot users"
      decision   = "allow"
      precedence = 1

      # The addresses come from var.portal_pilot_emails (see the top of this
      # file); this repository is public.
      include = [for e in var.portal_pilot_emails : { email = { email = e } }]
    },
    {
      id         = cloudflare_zero_trust_access_policy.zitadel_access_role.id
      precedence = 2
    },
  ]
}

# Same reasoning as portal_member_projects above, for the portal's fifth
# member. `alice` (infrastructure/cloudflare/portal/mcp-servers.tf) is a
# server resource and — once an admin completes its first DCR login and it
# is mapped in infrastructure/cloudflare/portal/mcp-portal.tf — a portal
# `servers[]` entry, but
# neither of those creates this third object, and without it the server is
# invisible in the portal for everyone regardless of how many tools it has.
resource "cloudflare_zero_trust_access_application" "portal_member_alice" {
  account_id = var.account_id
  name       = "MCP server: alice (via portal mcp.mctl.ai)"
  type       = "mcp"

  destinations = [
    {
      type          = "via_mcp_server_portal"
      mcp_server_id = "alice"
    },
  ]

  session_duration = "8760h"

  # Same two named addresses as every other portal member's app — this is
  # still the owner's private aggregate view, not a customer-facing door.
  policies = [
    {
      name       = "Phase 0 pilot users"
      decision   = "allow"
      precedence = 1

      # The addresses come from var.portal_pilot_emails (see the top of this
      # file); this repository is public.
      include = [for e in var.portal_pilot_emails : { email = { email = e } }]
    },
    {
      id         = cloudflare_zero_trust_access_policy.zitadel_access_role.id
      precedence = 2
    },
  ]
}

# Same reasoning as portal_member_projects above, for the portal's sixth
# member. `coolify` got its server resource in mctl-gitops#1366 and its portal
# `servers[]` entry through the dashboard, with 22 read-only tools enabled per
# mctlhq/mctl-coolify-mcp docs/portal-allowlist.json -- and was still absent
# from mcp.mctl.ai for the owner, exactly as alice was, until this third
# object existed. Refs mctlhq/mctl-gitops#1363.
resource "cloudflare_zero_trust_access_application" "portal_member_coolify" {
  account_id = var.account_id
  name       = "MCP server: coolify (via portal mcp.mctl.ai)"
  type       = "mcp"

  destinations = [
    {
      type          = "via_mcp_server_portal"
      mcp_server_id = "coolify"
    },
  ]

  session_duration = "8760h"

  # Same two named addresses as every other portal member's app. Coolify
  # controls the deployment estate, so this door must never be wider than
  # the owner's.
  policies = [
    {
      name       = "Phase 0 pilot users"
      decision   = "allow"
      precedence = 1

      # The addresses come from var.portal_pilot_emails (see the top of this
      # file); this repository is public.
      include = [for e in var.portal_pilot_emails : { email = { email = e } }]
    },
    {
      id         = cloudflare_zero_trust_access_policy.zitadel_access_role.id
      precedence = 2
    },
  ]
}

# The portal's seventh member, argocd. Same reasoning as portal_member_projects above:
# the server resource (infrastructure/cloudflare/portal/mcp-servers.tf) and its
# membership in the portal's servers[] do not create this third object, and without
# it the server is invisible in the portal for everyone.
resource "cloudflare_zero_trust_access_application" "portal_member_argocd" {
  account_id = var.account_id
  name       = "MCP server: argocd (via portal mcp.mctl.ai)"
  type       = "mcp"

  destinations = [
    {
      type          = "via_mcp_server_portal"
      mcp_server_id = "argocd"
    },
  ]

  session_duration = "8760h"

  # ZITADEL access role only. Unlike the other members this one has no pilot
  # (break-glass) door: the upstream (argocd-mcp.tf) is an admin surface that
  # admits ZITADEL only, so a pilot address would pass here and then be denied
  # by the upstream Access application.
  policies = [
    {
      id         = cloudflare_zero_trust_access_policy.zitadel_access_role.id
      precedence = 1
    },
  ]
}

# The portal's eighth member, grafana. Same reasoning as portal_member_argocd above:
# the server resource (infrastructure/cloudflare/portal/mcp-servers.tf) and its
# membership in the portal's servers[] do not create this third object, and without
# it the server is invisible in the portal for everyone. ZITADEL access role only,
# no pilot door: the upstream (grafana-mcp.tf) admits ZITADEL only.
resource "cloudflare_zero_trust_access_application" "portal_member_grafana" {
  account_id = var.account_id
  name       = "MCP server: grafana (via portal mcp.mctl.ai)"
  type       = "mcp"

  destinations = [
    {
      type          = "via_mcp_server_portal"
      mcp_server_id = "grafana"
    },
  ]

  session_duration = "8760h"

  policies = [
    {
      id         = cloudflare_zero_trust_access_policy.zitadel_access_role.id
      precedence = 1
    },
  ]
}

# Who may see the media server at home through the portal. The other members
# admit every login of the ZITADEL access role, i.e. every platform admin
# (portal-zitadel.tf). That server is one person's, so this member names the
# person: the address their ZITADEL account carries, not a pilot address.
#
# From the repository secret CF_PORTAL_HOME_OWNER_EMAILS (a JSON list), because
# this repository is public. It fails closed the same way as
# portal_pilot_emails above: no default, and an unset secret fails the plan.
variable "portal_home_owner_emails" {
  description = "ZITADEL addresses of the owner of the media server at home, the only ones its portal member admits."
  type        = list(string)
  sensitive   = true
  nullable    = false

  validation {
    condition = length(var.portal_home_owner_emails) > 0 && alltrue([
      for e in var.portal_home_owner_emails : can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", e))
    ])
    error_message = "portal_home_owner_emails must be a non-empty list of well-formed e-mail addresses (CF_PORTAL_HOME_OWNER_EMAILS)."
  }
}

# The portal's ninth member, streamline: the media server at home
# (access-stream.tf). Same reasoning as portal_member_projects above: without
# this third object the server is invisible in the portal for everyone.
#
# Deliberately NOT the reusable ZITADEL policy, which would show a private home
# server to every platform admin. `include` names the owner and `require` keeps
# it to ZITADEL logins, so no other provider can assert the address. The server
# itself also signs in one person only (zitadel-iac iac/streamline-home.tf).
resource "cloudflare_zero_trust_access_application" "portal_member_streamline" {
  account_id = var.account_id
  name       = "MCP server: streamline (via portal mcp.mctl.ai)"
  type       = "mcp"

  destinations = [
    {
      type          = "via_mcp_server_portal"
      mcp_server_id = "streamline"
    },
  ]

  session_duration = "8760h"

  policies = [
    {
      name       = "Owner of the media server at home"
      decision   = "allow"
      precedence = 1

      include = [for e in var.portal_home_owner_emails : { email = { email = e } }]
      require = [
        { login_method = { id = cloudflare_zero_trust_access_identity_provider.zitadel.id } },
      ]
    },
  ]
}

# The portal's tenth member, umami. Same reasoning as portal_member_grafana above:
# without this object the server is invisible in the portal for everyone. ZITADEL
# access role only, no pilot door: the upstream (umami-mcp.tf) admits ZITADEL only.
resource "cloudflare_zero_trust_access_application" "portal_member_umami" {
  account_id = var.account_id
  name       = "MCP server: umami (via portal mcp.mctl.ai)"
  type       = "mcp"

  destinations = [
    {
      type          = "via_mcp_server_portal"
      mcp_server_id = "umami"
    },
  ]

  session_duration = "8760h"

  policies = [
    {
      id         = cloudflare_zero_trust_access_policy.zitadel_access_role.id
      precedence = 1
    },
  ]
}
