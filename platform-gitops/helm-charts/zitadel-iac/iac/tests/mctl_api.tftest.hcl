# Tenant access to the MCTL API project and its /oauth/authorize upstream
# client (mctl-api.tf), run in CI (`tofu test`) against mocked providers. Plans are targeted, as in
# admins.tftest.hcl: the root's import blocks crash the mock providers.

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
  family_users         = jsonencode({ p1 = jsonencode({ email = "f@example.com", first_name = "F", last_name = "M", photos = true }) })
  customers_github_idp = jsonencode({ client_id = "test-id", client_secret = "test-secret" })
  # A valid value, as in the other test files: targeted plans prune the
  # validation of platform_admins today, which nothing here should rely on.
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

run "every_tenant_organization_is_granted_mctl_api" {
  command = plan
  plan_options {
    target = [zitadel_project_grant.mctl_api_tenant]
  }

  # Known ids at plan time, so the grant's references can be compared.
  # Overrides apply to every instance of a resource.
  override_resource {
    target = zitadel_project.mctl_api
    values = { id = "mctl-api-project" }
  }
  override_resource {
    target = zitadel_org.tenant
    values = { id = "tenant-org" }
  }

  assert {
    condition     = toset(keys(zitadel_project_grant.mctl_api_tenant)) == toset(["acme", "erpact"])
    error_message = "Every tenant organization must be granted MCTL API, or its users get no token for it (has_project_check)."
  }
  assert {
    condition     = alltrue([for g in zitadel_project_grant.mctl_api_tenant : g.project_id == "mctl-api-project"])
    error_message = "The grant must be of the MCTL API project."
  }
  assert {
    condition     = alltrue([for g in zitadel_project_grant.mctl_api_tenant : g.granted_org_id == "tenant-org"])
    error_message = "The grant must go to the tenant organization."
  }
  assert {
    condition     = alltrue([for g in zitadel_project_grant.mctl_api_tenant : g.org_id == "100000000000000001"])
    error_message = "The grant must be made by MCTL, which owns the project."
  }
  # mctl-api reads no ZITADEL role; a tenant organization must have none to
  # hand out here.
  assert {
    condition     = alltrue([for g in zitadel_project_grant.mctl_api_tenant : g.role_keys == null])
    error_message = "The grant must carry no role keys."
  }
}

run "mctl_api_stays_closed_to_other_organizations" {
  command = plan
  plan_options {
    target = [zitadel_project.mctl_api]
  }
  assert {
    condition     = zitadel_project.mctl_api.has_project_check == true
    error_message = "has_project_check must stay on: off admits every organization of the instance, not only the granted tenants."
  }
}

# The client mctl-api signs people in with under OAUTH_UPSTREAM=zitadel or
# both (mctl-api#467). Each attribute is one mctl-api depends on or one that
# keeps the client closed.
run "oauth_upstream_client_is_a_confidential_pkce_web_client" {
  command = plan
  plan_options {
    target = [zitadel_application_oidc.mctl_api_oauth]
  }

  override_resource {
    target = zitadel_project.mctl_api
    values = { id = "mctl-api-project" }
  }

  assert {
    condition     = zitadel_application_oidc.mctl_api_oauth.name == "mctl-api-oauth"
    error_message = "The client is named mctl-api-oauth."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_oauth.project_id == "mctl-api-project" && zitadel_application_oidc.mctl_api_oauth.org_id == "100000000000000001"
    error_message = "The client must be in the MCTL API project of MCTL: has_project_check there is what limits who can sign in."
  }
  # Exactly mctl-api's callback (SELF_URL + /oauth/zitadel/callback): a second
  # entry would be a second place an authorization code can be sent.
  assert {
    condition     = zitadel_application_oidc.mctl_api_oauth.redirect_uris == tolist(["https://api.mctl.ai/oauth/zitadel/callback"])
    error_message = "The only redirect URI must be https://api.mctl.ai/oauth/zitadel/callback."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_oauth.app_type == "OIDC_APP_TYPE_WEB" && zitadel_application_oidc.mctl_api_oauth.auth_method_type == "OIDC_AUTH_METHOD_TYPE_BASIC"
    error_message = "The client must be a confidential web client authenticating with client_secret_basic."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_oauth.grant_types == tolist(["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]) && zitadel_application_oidc.mctl_api_oauth.response_types == tolist(["OIDC_RESPONSE_TYPE_CODE"])
    error_message = "Authorization code only: no implicit, refresh token or device grant."
  }
  # Every app of the project shares its audience, so a JWT access token of
  # this client would pass mctl-api's bearer check.
  assert {
    condition     = zitadel_application_oidc.mctl_api_oauth.access_token_type == "OIDC_TOKEN_TYPE_BEARER"
    error_message = "The access token must stay opaque (BEARER), never JWT."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_oauth.id_token_userinfo_assertion == true
    error_message = "id_token_userinfo_assertion must be on: mctl-api reads preferred_username from the ID token."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_oauth.dev_mode == false
    error_message = "dev_mode must stay off: on, ZITADEL accepts http redirects."
  }
}

# The client of the DevLoop decide page (mctl-api#964). The same attributes as
# mctl-api-oauth, because the same things keep it closed.
run "decide_client_is_a_confidential_pkce_web_client" {
  command = plan
  plan_options {
    target = [zitadel_application_oidc.mctl_api_decide]
  }

  override_resource {
    target = zitadel_project.mctl_api
    values = { id = "mctl-api-project" }
  }

  assert {
    condition     = zitadel_application_oidc.mctl_api_decide.name == "mctl-api-decide"
    error_message = "The client is named mctl-api-decide."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_decide.project_id == "mctl-api-project" && zitadel_application_oidc.mctl_api_decide.org_id == "100000000000000001"
    error_message = "The client must be in the MCTL API project of MCTL: has_project_check there is what limits who can sign in."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_decide.redirect_uris == tolist(["https://api.mctl.ai/devloop/decide/callback"])
    error_message = "The only redirect URI must be https://api.mctl.ai/devloop/decide/callback."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_decide.app_type == "OIDC_APP_TYPE_WEB" && zitadel_application_oidc.mctl_api_decide.auth_method_type == "OIDC_AUTH_METHOD_TYPE_BASIC"
    error_message = "The client must be a confidential web client authenticating with client_secret_basic."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_decide.grant_types == tolist(["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]) && zitadel_application_oidc.mctl_api_decide.response_types == tolist(["OIDC_RESPONSE_TYPE_CODE"])
    error_message = "Authorization code only: no implicit, refresh token or device grant."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_decide.access_token_type == "OIDC_TOKEN_TYPE_BEARER"
    error_message = "The access token must stay opaque (BEARER), never JWT."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_decide.id_token_userinfo_assertion == true
    error_message = "id_token_userinfo_assertion must be on: mctl-api reads preferred_username from the ID token."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_decide.dev_mode == false
    error_message = "dev_mode must stay off: on, ZITADEL accepts http redirects."
  }
}

# The client of the Glovo basket approval page (mctl-api#1006). The same
# attributes as mctl-api-decide, because the same things keep it closed.
run "glovo_basket_client_is_a_confidential_pkce_web_client" {
  command = plan
  plan_options {
    target = [zitadel_application_oidc.mctl_api_glovo_basket]
  }

  override_resource {
    target = zitadel_project.mctl_api
    values = { id = "mctl-api-project" }
  }

  assert {
    condition     = zitadel_application_oidc.mctl_api_glovo_basket.name == "mctl-api-glovo-basket"
    error_message = "The client is named mctl-api-glovo-basket."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_glovo_basket.project_id == "mctl-api-project" && zitadel_application_oidc.mctl_api_glovo_basket.org_id == "100000000000000001"
    error_message = "The client must be in the MCTL API project of MCTL: has_project_check there is what limits who can sign in."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_glovo_basket.redirect_uris == tolist(["https://api.mctl.ai/glovo/basket/approvals/callback"])
    error_message = "The only redirect URI must be https://api.mctl.ai/glovo/basket/approvals/callback."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_glovo_basket.app_type == "OIDC_APP_TYPE_WEB" && zitadel_application_oidc.mctl_api_glovo_basket.auth_method_type == "OIDC_AUTH_METHOD_TYPE_BASIC"
    error_message = "The client must be a confidential web client authenticating with client_secret_basic."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_glovo_basket.grant_types == tolist(["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]) && zitadel_application_oidc.mctl_api_glovo_basket.response_types == tolist(["OIDC_RESPONSE_TYPE_CODE"])
    error_message = "Authorization code only: no implicit, refresh token or device grant."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_glovo_basket.access_token_type == "OIDC_TOKEN_TYPE_BEARER"
    error_message = "The access token must stay opaque (BEARER), never JWT."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_glovo_basket.id_token_userinfo_assertion == true
    error_message = "id_token_userinfo_assertion must be on: mctl-api reads preferred_username from the ID token."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_glovo_basket.dev_mode == false
    error_message = "dev_mode must stay off: on, ZITADEL accepts http redirects."
  }
}

# The client of the self-service access page. The same attributes as the
# other page clients, because the same things keep it closed.
run "access_self_client_is_a_confidential_pkce_web_client" {
  command = plan
  plan_options {
    target = [zitadel_application_oidc.mctl_api_access_self]
  }

  override_resource {
    target = zitadel_project.mctl_api
    values = { id = "mctl-api-project" }
  }

  assert {
    condition     = zitadel_application_oidc.mctl_api_access_self.name == "mctl-api-glovo-access"
    error_message = "The client carries the name the page's documentation gives it."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_access_self.project_id == "mctl-api-project" && zitadel_application_oidc.mctl_api_access_self.org_id == "100000000000000001"
    error_message = "The client must be in the MCTL API project of MCTL: has_project_check there is what limits who can sign in."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_access_self.redirect_uris == tolist(["https://api.mctl.ai/glovo/access/callback"])
    error_message = "The only redirect URI must be the page's callback on https://api.mctl.ai."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_access_self.app_type == "OIDC_APP_TYPE_WEB" && zitadel_application_oidc.mctl_api_access_self.auth_method_type == "OIDC_AUTH_METHOD_TYPE_BASIC"
    error_message = "The client must be a confidential web client authenticating with client_secret_basic."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_access_self.grant_types == tolist(["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]) && zitadel_application_oidc.mctl_api_access_self.response_types == tolist(["OIDC_RESPONSE_TYPE_CODE"])
    error_message = "Authorization code only: no implicit, refresh token or device grant."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_access_self.access_token_type == "OIDC_TOKEN_TYPE_BEARER"
    error_message = "The access token must stay opaque (BEARER), never JWT."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_access_self.id_token_userinfo_assertion == true
    error_message = "id_token_userinfo_assertion must be on: mctl-api reads preferred_username from the ID token."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_access_self.dev_mode == false
    error_message = "dev_mode must stay off: on, ZITADEL accepts http redirects."
  }
}

# The client of the deploy approval page (mctl-api#1026). The same
# attributes as mctl-api-decide, because the same things keep it closed.
run "deploy_approval_client_is_a_confidential_pkce_web_client" {
  command = plan
  plan_options {
    target = [zitadel_application_oidc.mctl_api_deploy_approval]
  }

  override_resource {
    target = zitadel_project.mctl_api
    values = { id = "mctl-api-project" }
  }

  assert {
    condition     = zitadel_application_oidc.mctl_api_deploy_approval.name == "mctl-api-deploy-approval"
    error_message = "The client is named mctl-api-deploy-approval."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_deploy_approval.project_id == "mctl-api-project" && zitadel_application_oidc.mctl_api_deploy_approval.org_id == "100000000000000001"
    error_message = "The client must be in the MCTL API project of MCTL: has_project_check there is what limits who can sign in."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_deploy_approval.redirect_uris == tolist(["https://api.mctl.ai/deploy/approvals/callback"])
    error_message = "The only redirect URI must be https://api.mctl.ai/deploy/approvals/callback."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_deploy_approval.app_type == "OIDC_APP_TYPE_WEB" && zitadel_application_oidc.mctl_api_deploy_approval.auth_method_type == "OIDC_AUTH_METHOD_TYPE_BASIC"
    error_message = "The client must be a confidential web client authenticating with client_secret_basic."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_deploy_approval.grant_types == tolist(["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]) && zitadel_application_oidc.mctl_api_deploy_approval.response_types == tolist(["OIDC_RESPONSE_TYPE_CODE"])
    error_message = "Authorization code only: no implicit, refresh token or device grant."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_deploy_approval.access_token_type == "OIDC_TOKEN_TYPE_BEARER"
    error_message = "The access token must stay opaque (BEARER), never JWT."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_deploy_approval.id_token_userinfo_assertion == true
    error_message = "id_token_userinfo_assertion must be on: mctl-api reads preferred_username from the ID token."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_deploy_approval.dev_mode == false
    error_message = "dev_mode must stay off: on, ZITADEL accepts http redirects."
  }
}

# The client of the release approval page (mctl-api#1022 S2). The same
# attributes as mctl-api-deploy-approval, because the same things keep it closed.
run "release_approval_client_is_a_confidential_pkce_web_client" {
  command = plan
  plan_options {
    target = [zitadel_application_oidc.mctl_api_release_approval]
  }

  override_resource {
    target = zitadel_project.mctl_api
    values = { id = "mctl-api-project" }
  }

  assert {
    condition     = zitadel_application_oidc.mctl_api_release_approval.name == "mctl-api-release-approval"
    error_message = "The client is named mctl-api-release-approval."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_release_approval.project_id == "mctl-api-project" && zitadel_application_oidc.mctl_api_release_approval.org_id == "100000000000000001"
    error_message = "The client must be in the MCTL API project of MCTL: has_project_check there is what limits who can sign in."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_release_approval.redirect_uris == tolist(["https://api.mctl.ai/release/approvals/callback", "https://api.mctl.ai/release/window-approvals/callback", "https://api.mctl.ai/release/cloudflare-apply-approvals/callback", "https://api.mctl.ai/glovo/access-approvals/callback"])
    error_message = "The redirect URIs must be exactly the grant page callback, the release-window page callback, the cloudflare-apply page callback and the access decision page callback, all https://api.mctl.ai."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_release_approval.app_type == "OIDC_APP_TYPE_WEB" && zitadel_application_oidc.mctl_api_release_approval.auth_method_type == "OIDC_AUTH_METHOD_TYPE_BASIC"
    error_message = "The client must be a confidential web client authenticating with client_secret_basic."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_release_approval.grant_types == tolist(["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]) && zitadel_application_oidc.mctl_api_release_approval.response_types == tolist(["OIDC_RESPONSE_TYPE_CODE"])
    error_message = "Authorization code only: no implicit, refresh token or device grant."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_release_approval.access_token_type == "OIDC_TOKEN_TYPE_BEARER"
    error_message = "The access token must stay opaque (BEARER), never JWT."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_release_approval.id_token_userinfo_assertion == true
    error_message = "id_token_userinfo_assertion must be on: mctl-api reads preferred_username from the ID token."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_release_approval.dev_mode == false
    error_message = "dev_mode must stay off: on, ZITADEL accepts http redirects."
  }
}

# The Job patches one Secret for three consumers. The new keys must carry the
# new client's credentials, not the link client's, and the keys mctl-api and
# the CLI already read must stay.
run "oauth_upstream_client_reaches_the_mctl_api_secret" {
  command = plan
  plan_options {
    target = [kubernetes_secret_v1_data.mctl_api_oidc]
  }

  override_resource {
    target = zitadel_application_api.mctl_api
    values = { client_id = "api-client-id" }
  }
  override_resource {
    target = zitadel_application_oidc.mctl_cli
    values = { client_id = "cli-client-id" }
  }
  override_resource {
    target = zitadel_application_oidc.mctl_api_link
    values = { client_id = "link-client-id", client_secret = "link-client-secret" }
  }
  override_resource {
    target = zitadel_application_oidc.mctl_api_oauth
    values = { client_id = "oauth-client-id", client_secret = "oauth-client-secret" }
  }
  override_resource {
    target = zitadel_application_oidc.mctl_api_dev
    values = { client_id = "dev-client-id", client_secret = "dev-client-secret" }
  }
  override_resource {
    target = zitadel_application_oidc.mctl_api_decide
    values = { client_id = "decide-client-id", client_secret = "decide-client-secret" }
  }
  override_resource {
    target = zitadel_application_oidc.mctl_api_glovo_basket
    values = { client_id = "glovo-basket-client-id", client_secret = "glovo-basket-client-secret" }
  }
  override_resource {
    target = zitadel_application_oidc.mctl_api_access_self
    values = { client_id = "access-self-client-id", client_secret = "access-self-client-secret" }
  }
  override_resource {
    target = zitadel_application_oidc.mctl_api_deploy_approval
    values = { client_id = "deploy-approval-client-id", client_secret = "deploy-approval-client-secret" }
  }
  override_resource {
    target = zitadel_application_oidc.mctl_api_release_approval
    values = { client_id = "release-approval-client-id", client_secret = "release-approval-client-secret" }
  }
  override_resource {
    target = zitadel_org.customers
    values = { id = "customers-org-id" }
  }
  override_resource {
    target = zitadel_project.mctl_api
    values = { id = "mctl-api-project" }
  }
  override_resource {
    target = zitadel_machine_user.c2_consent_reader
    values = { id = "consent-reader-user" }
  }
  override_resource {
    target = zitadel_machine_user.orchestrator_devloop
    values = { id = "orchestrator-user-id" }
  }

  assert {
    condition     = kubernetes_secret_v1_data.mctl_api_oidc.metadata[0].name == "mctl-api-oidc-zitadel" && kubernetes_secret_v1_data.mctl_api_oidc.metadata[0].namespace == "mctl-api"
    error_message = "The keys go into mctl-api/mctl-api-oidc-zitadel, the Secret the chart's oauthZitadelSecret names."
  }
  assert {
    condition = toset(keys(kubernetes_secret_v1_data.mctl_api_oidc.data)) == toset([
      "MCTL_OIDC_PROVIDERS",
      "MCTL_CLI_ZITADEL_CLIENT_ID",
      "ZITADEL_LINK_CLIENT_ID",
      "ZITADEL_LINK_CLIENT_SECRET",
      "OAUTH_ZITADEL_CLIENT_ID",
      "OAUTH_ZITADEL_CLIENT_SECRET",
      "DEVLOOP_DECIDE_CLIENT_ID",
      "DEVLOOP_DECIDE_CLIENT_SECRET",
      "GLOVO_BASKET_UI_CLIENT_ID",
      "GLOVO_BASKET_UI_CLIENT_SECRET",
      "GLOVO_ACCESS_SELF_UI_CLIENT_ID",
      "GLOVO_ACCESS_SELF_UI_CLIENT_SECRET",
      "DEPLOY_APPROVAL_UI_CLIENT_ID",
      "DEPLOY_APPROVAL_UI_CLIENT_SECRET",
      "RELEASE_APPROVAL_UI_CLIENT_ID",
      "RELEASE_APPROVAL_UI_CLIENT_SECRET",
      "MCTL_API_DEV_ZITADEL_CLIENT_ID",
      "MCTL_API_DEV_ZITADEL_CLIENT_SECRET",
    ])
    error_message = "mctl-api/mctl-api-oidc-zitadel must carry exactly the eighteen keys its consumers read."
  }
  assert {
    condition     = nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["MCTL_API_DEV_ZITADEL_CLIENT_ID"]) == "dev-client-id" && nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["MCTL_API_DEV_ZITADEL_CLIENT_SECRET"]) == "dev-client-secret"
    error_message = "The development keys must carry the mctl-api-dev client's credentials, never a production client's."
  }
  assert {
    condition     = nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["OAUTH_ZITADEL_CLIENT_ID"]) == "oauth-client-id"
    error_message = "OAUTH_ZITADEL_CLIENT_ID must be the mctl-api-oauth client id."
  }
  assert {
    condition     = nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["OAUTH_ZITADEL_CLIENT_SECRET"]) == "oauth-client-secret"
    error_message = "OAUTH_ZITADEL_CLIENT_SECRET must be the mctl-api-oauth client secret."
  }
  assert {
    condition     = nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["ZITADEL_LINK_CLIENT_ID"]) == "link-client-id" && nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["ZITADEL_LINK_CLIENT_SECRET"]) == "link-client-secret"
    error_message = "The link client's keys must still carry the link client's credentials."
  }
  assert {
    condition     = nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["DEVLOOP_DECIDE_CLIENT_ID"]) == "decide-client-id" && nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["DEVLOOP_DECIDE_CLIENT_SECRET"]) == "decide-client-secret"
    error_message = "The decide keys must carry the mctl-api-decide client's credentials, never another flow's."
  }
  assert {
    condition     = nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["GLOVO_BASKET_UI_CLIENT_ID"]) == "glovo-basket-client-id" && nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["GLOVO_BASKET_UI_CLIENT_SECRET"]) == "glovo-basket-client-secret"
    error_message = "The Glovo basket keys must carry the mctl-api-glovo-basket client's credentials, never another flow's."
  }
  assert {
    condition     = nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["GLOVO_ACCESS_SELF_UI_CLIENT_ID"]) == "access-self-client-id" && nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["GLOVO_ACCESS_SELF_UI_CLIENT_SECRET"]) == "access-self-client-secret"
    error_message = "The self-service access page keys must carry that page's client credentials, never another flow's."
  }
  assert {
    condition     = nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["DEPLOY_APPROVAL_UI_CLIENT_ID"]) == "deploy-approval-client-id" && nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["DEPLOY_APPROVAL_UI_CLIENT_SECRET"]) == "deploy-approval-client-secret"
    error_message = "The deploy approval keys must carry the mctl-api-deploy-approval client's credentials, never another flow's."
  }
  assert {
    condition     = nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["RELEASE_APPROVAL_UI_CLIENT_ID"]) == "release-approval-client-id" && nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["RELEASE_APPROVAL_UI_CLIENT_SECRET"]) == "release-approval-client-secret"
    error_message = "The release approval keys must carry the mctl-api-release-approval client's credentials, never another flow's."
  }
  assert {
    condition     = nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["MCTL_CLI_ZITADEL_CLIENT_ID"]) == "cli-client-id"
    error_message = "MCTL_CLI_ZITADEL_CLIENT_ID must still be the CLI's client id."
  }
  # `name` and `issuer` key external_identities, and OAUTH_ZITADEL_PROVIDER
  # and ZITADEL_LINK_PROVIDER both default to this entry's name.
  # customers_org_id is the customers org itself: mctl-api refuses to boot
  # unless it equals ZITADEL_HOOK_CUSTOMERS_ORG_ID (customers.tf).
  assert {
    condition = nonsensitive(jsondecode(kubernetes_secret_v1_data.mctl_api_oidc.data["MCTL_OIDC_PROVIDERS"])) == [
      {
        name              = "zitadel"
        issuer            = "https://auth.mctl.ai"
        audiences         = ["api-client-id"]
        customers_org_id  = "customers-org-id"
        service_subjects  = { "consent-reader-user" = "mctl-api-project" }
        subject_audiences = { "orchestrator-user-id" = ["mctl-api-project"] }
      },
    ]
    error_message = "MCTL_OIDC_PROVIDERS must stay the single `zitadel` entry with the API application's audience and the customers org id, plus the C2 consent reader as a service subject and the project audience for the orchestrator machine user only."
  }
}

# The development client for local runs (mctl-api#693). dev_mode is on by
# design here, so what keeps it harmless is checked instead: its own project
# (no production audience), the one localhost callback, and the same client
# shape as mctl-api-oauth.
run "dev_client_is_isolated_and_localhost_only" {
  command = plan
  plan_options {
    target = [zitadel_application_oidc.mctl_api_dev, zitadel_application_oidc.mctl_api_oauth]
  }

  # Mocked ids are otherwise identical; distinct ids make the comparison
  # below about the references, not about the mock.
  override_resource {
    target = zitadel_project.mctl_api
    values = { id = "mctl-api-project" }
  }
  override_resource {
    target = zitadel_project.mctl_api_dev
    values = { id = "mctl-api-dev-project" }
  }

  assert {
    condition     = zitadel_application_oidc.mctl_api_dev.project_id == "mctl-api-dev-project" && zitadel_application_oidc.mctl_api_dev.project_id != zitadel_application_oidc.mctl_api_oauth.project_id
    error_message = "mctl-api-dev needs a project of its own, or its tokens would carry mctl-api's audience."
  }
  assert {
    condition     = zitadel_project.mctl_api_dev.has_project_check == true && zitadel_application_oidc.mctl_api_dev.org_id == "100000000000000001"
    error_message = "The development project belongs to MCTL with has_project_check on, so only MCTL's users can sign in."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_dev.redirect_uris == tolist(["http://localhost:8080/oauth/zitadel/callback"])
    error_message = "The only redirect URI must be http://localhost:8080/oauth/zitadel/callback: dev_mode would accept any other http one."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_dev.app_type == "OIDC_APP_TYPE_WEB" && zitadel_application_oidc.mctl_api_dev.auth_method_type == "OIDC_AUTH_METHOD_TYPE_BASIC"
    error_message = "The client must be a confidential web client: mctl-api's ZITADEL upstream sends a client secret."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_dev.grant_types == tolist(["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]) && zitadel_application_oidc.mctl_api_dev.response_types == tolist(["OIDC_RESPONSE_TYPE_CODE"])
    error_message = "Authorization code only: no implicit, refresh token or device grant."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_dev.access_token_type == "OIDC_TOKEN_TYPE_BEARER" && zitadel_application_oidc.mctl_api_dev.id_token_userinfo_assertion == true
    error_message = "Opaque access token and preferred_username in the ID token, as mctl-api-oauth."
  }
  assert {
    condition     = zitadel_application_oidc.mctl_api_oauth.dev_mode == false && zitadel_application_oidc.mctl_api_oauth.redirect_uris == tolist(["https://api.mctl.ai/oauth/zitadel/callback"])
    error_message = "The production client must not pick up the development settings."
  }
}
