# The Agent Connect decide-page client and its Secret (mctl-api-collab.tf), run
# in CI (`tofu test`) against mocked providers. Plans are targeted, as in
# mctl_api.tftest.hcl: the root's import blocks crash the mock providers.

mock_provider "zitadel" {
  mock_data "zitadel_orgs" {
    defaults = { ids = ["100000000000000001"] }
  }
  mock_data "zitadel_human_users" {
    defaults = { user_ids = ["100000000000000002"] }
  }
}

mock_provider "kubernetes" {}

variables {
  smtp_password        = "test"
  family_synced_at     = "2999-01-01T00:00:00Z"
  family_users         = jsonencode({ p1 = jsonencode({ email = "f@example.com", first_name = "F", last_name = "M", photos = true }) })
  customers_github_idp = jsonencode({ client_id = "test-id", client_secret = "test-secret" })
  platform_admins = jsonencode({
    admin = jsonencode({ email = "p@example.com", first_name = "P", last_name = "A" })
  })
  tenant_users = jsonencode({
    acme = jsonencode({
      auser = jsonencode({ email = "a@example.com", first_name = "A", last_name = "U" })
    })
    erpact = jsonencode({
      tuser = jsonencode({ email = "t@example.com", first_name = "T", last_name = "U" })
    })
  })
}

# The client is confidential, code-only with PKCE-capable web flow, opaque
# access token, and its ONE redirect is the fixed Connect host. A second
# redirect (a preview host, a loopback) would let a code reach a page that the
# __Host- cookie and the audience isolation assume cannot exist.
run "collab_client_is_a_confidential_web_client_with_one_connect_redirect" {
  command = plan
  plan_options {
    target = [zitadel_application_oidc.mctl_api_collab]
  }

  override_resource {
    target = zitadel_project.mctl_api
    values = { id = "mctl-api-project" }
  }

  assert {
    condition     = zitadel_application_oidc.mctl_api_collab.name == "mctl-api-collab"
    error_message = "The client is named mctl-api-collab."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_collab.project_id == "mctl-api-project" && zitadel_application_oidc.mctl_api_collab.org_id == "100000000000000001"
    error_message = "The client must be in the MCTL API project of MCTL: has_project_check there is what limits who can sign in."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_collab.redirect_uris == tolist(["https://connect.mctl.ai/collab/callback"])
    error_message = "The only redirect URI is https://connect.mctl.ai/collab/callback: the Connect host is fixed in mctl-api."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_collab.app_type == "OIDC_APP_TYPE_WEB" && zitadel_application_oidc.mctl_api_collab.auth_method_type == "OIDC_AUTH_METHOD_TYPE_BASIC"
    error_message = "The client must be a confidential web client authenticating with client_secret_basic."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_collab.grant_types == tolist(["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]) && zitadel_application_oidc.mctl_api_collab.response_types == tolist(["OIDC_RESPONSE_TYPE_CODE"])
    error_message = "Authorization code only: no implicit, refresh token or device grant."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_collab.access_token_type == "OIDC_TOKEN_TYPE_BEARER"
    error_message = "The access token must stay opaque (BEARER), never JWT."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_collab.id_token_userinfo_assertion == true
    error_message = "id_token_userinfo_assertion must be on: mctl-api reads the display name from the ID token."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_collab.dev_mode == false
    error_message = "dev_mode must stay off: on, ZITADEL accepts http redirects."
  }
}

# The credentials go into their OWN Secret, with exactly the two keys mctl-api
# reads, and they are this client's, not another page's.
run "collab_credentials_reach_their_own_secret" {
  command = plan
  plan_options {
    target = [kubernetes_secret_v1_data.collab_ui_env]
  }

  override_resource {
    target = zitadel_application_oidc.mctl_api_collab
    values = { client_id = "collab-client-id", client_secret = "collab-client-secret" }
  }

  assert {
    condition     = kubernetes_secret_v1_data.collab_ui_env.metadata[0].name == "mctl-api-collab-ui" && kubernetes_secret_v1_data.collab_ui_env.metadata[0].namespace == "mctl-api"
    error_message = "The keys go into mctl-api/mctl-api-collab-ui, the Secret mctl-api lists in envFromOptionalSecrets."
  }
  assert {
    condition     = toset(keys(kubernetes_secret_v1_data.collab_ui_env.data)) == toset(["COLLAB_UI_CLIENT_ID", "COLLAB_UI_CLIENT_SECRET"])
    error_message = "The Secret carries exactly COLLAB_UI_CLIENT_ID and COLLAB_UI_CLIENT_SECRET."
  }
  assert {
    condition     = nonsensitive(kubernetes_secret_v1_data.collab_ui_env.data["COLLAB_UI_CLIENT_ID"]) == "collab-client-id" && nonsensitive(kubernetes_secret_v1_data.collab_ui_env.data["COLLAB_UI_CLIENT_SECRET"]) == "collab-client-secret"
    error_message = "The keys must carry the mctl-api-collab client's own credentials."
  }
  assert {
    condition     = kubernetes_secret_v1_data.collab_ui_env.field_manager == "zitadel-iac"
    error_message = "The Job writes the data as field manager zitadel-iac, so Argo CD never owns .data."
  }
}
