# Registration only. This project has no tenant grants, platform roles or
# client secret. Home access additionally requires a pinned subject and
# a signed grant from the Mac. Activation belongs to a separate release.
resource "zitadel_project" "streamline" {
  org_id            = local.mctl_org_id
  name              = "Streamline Pilot"
  has_project_check = true

  lifecycle {
    prevent_destroy = true
  }
}

resource "zitadel_application_oidc" "streamline" {
  org_id            = local.mctl_org_id
  project_id        = zitadel_project.streamline.id
  name              = "streamline-pilot"
  app_type          = "OIDC_APP_TYPE_WEB"
  auth_method_type  = "OIDC_AUTH_METHOD_TYPE_NONE"
  grant_types       = ["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]
  response_types    = ["OIDC_RESPONSE_TYPE_CODE"]
  redirect_uris     = ["https://streamline-pilot.mctl.ai/authorize"]
  access_token_type = "OIDC_TOKEN_TYPE_BEARER"
  dev_mode          = false

  lifecycle {
    prevent_destroy = true
  }
}

# Use the existing namespace permissions, as for cloudflare_access_oidc.
resource "kubernetes_secret_v1" "streamline_oidc" {
  metadata {
    name      = "streamline-pilot-oidc"
    namespace = "zitadel"
    labels = {
      "app.kubernetes.io/name"       = "zitadel-iac"
      "app.kubernetes.io/managed-by" = "zitadel-iac"
    }
  }
  data = {
    clientID = zitadel_application_oidc.streamline.client_id
  }
}

# Select the existing personal account by its stable IaC key. Never use a
# mutable login, e-mail or first sign-in as proof of ownership. No user or
# entitlement is provisioned here. The digest matches the pilot's OIDC check.
locals {
  streamline_subject = try(zitadel_human_user.platform_admin["dmitrii"].id, "")
  streamline_digest = trimsuffix(replace(replace(base64sha256(join("\n", [
    "https://auth.mctl.ai",
    zitadel_application_oidc.streamline.client_id,
    local.streamline_subject,
  ])), "+", "-"), "/", "_"), "=")
}

resource "kubernetes_secret_v1_data" "streamline_owner" {
  metadata {
    name      = "streamline-pilot-oidc-zitadel"
    namespace = "labs"
  }

  data = {
    MCTL_OIDC_CLIENT_ID = zitadel_application_oidc.streamline.client_id
    MCTL_OWNER_BINDING  = sensitive(local.streamline_digest)
  }

  field_manager = "zitadel-iac"
  force         = true

  lifecycle {
    precondition {
      condition     = length(local.streamline_subject) > 0
      error_message = "The existing Streamline owner must be present before enrollment."
    }
  }
}
