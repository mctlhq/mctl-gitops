# Sign-in for the media server at home (streamline-home.tf), run in CI
# (`tofu test`) against mocked providers. Plans are targeted, as in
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
  customers_github_idp = jsonencode({ client_id = "test-id", client_secret = "test-secret" })
  platform_admins = jsonencode({
    dmitrii = jsonencode({ email = "p@example.com", first_name = "P", last_name = "A" })
    other   = jsonencode({ email = "q@example.com", first_name = "Q", last_name = "A" })
  })
  family_users = jsonencode({
    p1 = jsonencode({ email = "one@example.com", first_name = "One", last_name = "F", photos = true })
  })
  tenant_users = jsonencode({
    acme = jsonencode({
      auser = jsonencode({ email = "a@example.com", first_name = "A", last_name = "U" })
    })
  })
}

run "the_project_refuses_users_without_a_grant" {
  command = plan
  plan_options {
    target = [zitadel_project.streamline_home]
  }

  assert {
    condition     = zitadel_project.streamline_home.project_role_check == true && zitadel_project.streamline_home.has_project_check == true
    error_message = "Without both checks any ZITADEL account, customers included, can sign in to the media server at home."
  }
}

run "one_person_holds_the_grant" {
  command = plan
  plan_options {
    target = [zitadel_user_grant.streamline_home]
  }

  assert {
    condition     = toset(keys(zitadel_user_grant.streamline_home)) == toset(["dmitrii"])
    error_message = "Only the owner's personal account may hold the grant, not every platform admin and no tenant user."
  }
}

run "a_public_client_with_one_callback" {
  command = plan
  plan_options {
    target = [zitadel_application_oidc.streamline_home]
  }

  assert {
    condition = (
      zitadel_application_oidc.streamline_home.auth_method_type == "OIDC_AUTH_METHOD_TYPE_NONE" &&
      !zitadel_application_oidc.streamline_home.dev_mode &&
      toset(zitadel_application_oidc.streamline_home.redirect_uris) == toset(["https://stream.mctl.ai/auth/oidc/mctl/callback"]) &&
      toset(zitadel_application_oidc.streamline_home.grant_types) == toset(["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"])
    )
    error_message = "The client must stay a PKCE-only code client that returns to stream.mctl.ai and nowhere else."
  }
}

run "a_missing_owner_stops_the_plan" {
  command = plan
  plan_options {
    target = [zitadel_project_role.streamline_home]
  }
  variables {
    platform_admins = jsonencode({
      other = jsonencode({ email = "q@example.com", first_name = "Q", last_name = "A" })
    })
  }

  expect_failures = [zitadel_project_role.streamline_home]
}
