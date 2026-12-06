# The decide pages of Agent Connect (mctl-api internal/api/collab_decide_page.go,
# mctlhq/.github#453): an invitation or a grant request creates a pending
# record, and the person it concerns opens https://connect.mctl.ai/collab/...
# and decides it there, signed in fresh (prompt=login, max_age=0, PKCE, nonce).
# mctl-api reads the ID token only and resolves the person to their linked
# principal by subject (auth.UserForSignIn); the store checks that the signer
# is the bound party, the page grants nothing by itself.
#
# A client of its own, not a redirect on another page's client: the ID token's
# aud is the client id, so a token issued for the deploy, release or basket
# pages is never accepted here and the reverse, the secrets rotate apart, and
# removing this client touches no other decision. Same shape as the other page
# clients: client secret plus PKCE, one redirect, opaque (BEARER) access token,
# because a JWT access token of any app in this project would pass mctl-api's
# JWT bearer check. Do not switch it to JWT. Not in
# ZITADEL_HOOK_CLAIM_CLIENT_IDS (customers.tf): like the deploy page it resolves
# a linked identity by subject and reads no customer claim.
#
# The one redirect is on the FIXED Connect host. The host is a constant in
# mctl-api (auth.ConnectHost) and the page cookie is __Host- bound to it, so
# there is deliberately no second redirect for a preview or another domain.
resource "zitadel_application_oidc" "mctl_api_collab" {
  org_id     = local.mctl_org_id
  project_id = zitadel_project.mctl_api.id
  name       = "mctl-api-collab"

  app_type                    = "OIDC_APP_TYPE_WEB"
  auth_method_type            = "OIDC_AUTH_METHOD_TYPE_BASIC"
  grant_types                 = ["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]
  response_types              = ["OIDC_RESPONSE_TYPE_CODE"]
  redirect_uris               = ["https://connect.mctl.ai/collab/callback"]
  access_token_type           = "OIDC_TOKEN_TYPE_BEARER"
  dev_mode                    = false
  id_token_userinfo_assertion = true
}

# The client's credentials for mctl-api: COLLAB_UI_CLIENT_ID and
# COLLAB_UI_CLIENT_SECRET, read through envFromOptionalSecrets. A Secret of its
# own, not two more keys in mctl-api-oidc-zitadel: the chart has no slot for
# them, and a separate object keeps the secret, its Job permission and its
# rotation apart from every other page. Nothing reads these keys until the
# mctl-api values list this Secret and set COLLAB_UI_ENABLED to "true" (it is
# "false"), and the pages stay unmounted without them. mctl-api reads them at
# container start: bump ROLLOUT_MARKER after the Job first writes them.
resource "kubernetes_secret_v1_data" "collab_ui_env" {
  metadata {
    name      = "mctl-api-collab-ui"
    namespace = "mctl-api"
  }

  data = {
    COLLAB_UI_CLIENT_ID     = zitadel_application_oidc.mctl_api_collab.client_id
    COLLAB_UI_CLIENT_SECRET = zitadel_application_oidc.mctl_api_collab.client_secret
  }

  field_manager = "zitadel-iac"
  # Created by Argo CD with no data (infra-components/mctl-platform/mctl-api/
  # collab-ui.yaml); see forgejo.tf.
  force = true
}
