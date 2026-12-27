# Sign-in for the media server at home (Streamline, https://stream.mctl.ai).
# Not the Streamline Pilot of streamline.tf, which is the relay in this cluster.
#
# One personal account holds the grant, and both checks are on, so ZITADEL
# refuses everybody else before the server hears of them. The server opens no
# accounts by itself: a sign-in is linked once to the account that is there
# already, by its verified e-mail, and is known by `sub` from then on.
#
# A public client with PKCE and no secret, as cloudflare-access.tf: the server
# sends a code_verifier, and nothing secret has to travel to the Mac at home.
# The server insists on a client secret in its settings, so it holds a
# placeholder that ZITADEL ignores for this kind of client.
#
# Its own project, since ZITADEL puts the client ids of every application of a
# project into `aud`.

locals {
  # The callback carries the provider id of the server's settings (auth.oidc).
  streamline_home_callback = "https://stream.mctl.ai/auth/oidc/mctl/callback"

  # The one person, by the stable key of admins.tf. Not every platform admin.
  streamline_home_users = {
    for key, user in zitadel_human_user.platform_admin : key => user.id
    if key == "dmitrii"
  }
}

resource "zitadel_project" "streamline_home" {
  org_id = local.mctl_org_id
  name   = "Streamline at home"

  project_role_check = true
  has_project_check  = true

  lifecycle {
    prevent_destroy = true

    precondition {
      condition     = length(data.zitadel_orgs.mctl.ids) == 1
      error_message = "Expected exactly one ZITADEL organization named \"MCTL\"."
    }
  }
}

resource "zitadel_project_role" "streamline_home" {
  org_id       = local.mctl_org_id
  project_id   = zitadel_project.streamline_home.id
  role_key     = "owner"
  display_name = "Owner of the media server"

  lifecycle {
    # Without the account the grant would go in silence, and nobody could sign
    # in. The check is here because a resource without instances checks nothing.
    precondition {
      condition     = length(local.streamline_home_users) == 1
      error_message = "platform_admins has no \"dmitrii\", so nobody could sign in to the media server at home. Name its new owner in streamline_home_users."
    }
  }
}

resource "zitadel_user_grant" "streamline_home" {
  for_each = local.streamline_home_users

  org_id     = local.mctl_org_id
  user_id    = each.value
  project_id = zitadel_project.streamline_home.id
  role_keys  = [zitadel_project_role.streamline_home.role_key]
}

resource "zitadel_application_oidc" "streamline_home" {
  org_id     = local.mctl_org_id
  project_id = zitadel_project.streamline_home.id
  name       = "streamline-home"

  app_type          = "OIDC_APP_TYPE_WEB"
  auth_method_type  = "OIDC_AUTH_METHOD_TYPE_NONE"
  grant_types       = ["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]
  response_types    = ["OIDC_RESPONSE_TYPE_CODE"]
  redirect_uris     = [local.streamline_home_callback]
  access_token_type = "OIDC_TOKEN_TYPE_BEARER"
  dev_mode          = false
  # The server reads email and email_verified from the ID token.
  id_token_userinfo_assertion = true

  # A new application would have a new client id, which the server at home does
  # not know.
  lifecycle {
    prevent_destroy = true
  }
}

# Not a secret, but ZITADEL generates it: the operator copies it into the
# settings of the server (as for cloudflare_access_oidc).
resource "kubernetes_secret_v1" "streamline_home_oidc" {
  metadata {
    name      = "streamline-home-oidc"
    namespace = "zitadel"
    labels = {
      "app.kubernetes.io/name"       = "zitadel-iac"
      "app.kubernetes.io/managed-by" = "zitadel-iac"
    }
  }

  data = {
    clientID = zitadel_application_oidc.streamline_home.client_id
  }
}
