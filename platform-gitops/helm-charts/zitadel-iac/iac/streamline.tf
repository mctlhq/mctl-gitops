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
