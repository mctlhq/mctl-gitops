# Photos sign-in and family accounts (photos.tf), run in CI (`tofu test`)
# against mocked providers. Plans are targeted, as in admins.tftest.hcl: the
# root's import blocks crash the mock providers.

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
    admin  = jsonencode({ email = "p@example.com", first_name = "P", last_name = "A" })
    padmin = jsonencode({ email = "q@example.com", first_name = "Q", last_name = "A", photos = true })
  })
  tenant_users = jsonencode({
    acme = jsonencode({
      auser = jsonencode({ email = "a@example.com", first_name = "A", last_name = "U" })
    })
  })
  family_users = jsonencode({
    p1 = jsonencode({ email = "one@example.com", first_name = "One", last_name = "F", photos = true })
    p2 = jsonencode({ email = "two@example.com", first_name = "Two", last_name = "F", photos = false, preferred_language = "ru" })
  })
}

run "the_project_refuses_users_without_a_grant" {
  command = plan
  plan_options {
    target = [zitadel_project.photos]
  }

  assert {
    condition     = zitadel_project.photos.project_role_check == true && zitadel_project.photos.has_project_check == true
    error_message = "Without both checks any ZITADEL account, customers included, can sign in to Photos."
  }
}

run "only_the_family_organization_holds_the_project" {
  command = plan
  plan_options {
    target = [zitadel_project_grant.photos_family]
  }
  override_resource {
    target = zitadel_project.photos
    values = { id = "photos-project" }
  }
  override_resource {
    target = zitadel_org.family
    values = { id = "family-org" }
  }

  assert {
    condition     = zitadel_project_grant.photos_family.granted_org_id == "family-org" && zitadel_project_grant.photos_family.project_id == "photos-project" && zitadel_project_grant.photos_family.org_id == "100000000000000001"
    error_message = "MCTL must grant the Photos project to the family organization."
  }
  assert {
    condition     = toset(zitadel_project_grant.photos_family.role_keys) == toset(["photos-user"])
    error_message = "The family organization may hand out photos-user and nothing else."
  }
}

# An organization login policy replaces the instance one as a whole. The loop
# runs over every attribute the provider has, so one added later is compared too.
run "the_family_login_policy_differs_only_in_the_redirect" {
  command = plan
  variables {
    import_default_login_policy = false
  }
  plan_options {
    target = [zitadel_login_policy.family]
  }
  override_resource {
    target = zitadel_org.family
    values = { id = "family-org" }
  }

  assert {
    condition = alltrue([
      for name, value in zitadel_login_policy.family :
      value == zitadel_default_login_policy.default[name]
      if !contains(["id", "org_id", "default_redirect_uri"], name)
    ])
    error_message = "The family login policy must equal the instance default in every attribute but default_redirect_uri: anything else changes how family signs in."
  }
  assert {
    condition     = zitadel_login_policy.family.org_id == "family-org" && zitadel_login_policy.family.default_redirect_uri == "https://photos.mctl.ai"
    error_message = "Only the family organization is sent to Photos after a sign-in without an application."
  }
}

run "every_member_gets_an_account_under_an_opaque_address" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  override_resource {
    target = zitadel_org.family
    values = { id = "family-org" }
  }

  assert {
    condition     = toset(keys(zitadel_human_user.family)) == toset(["p1", "p2"])
    error_message = "One account per family entry, addressed by its handle."
  }
  assert {
    condition     = alltrue([for u in zitadel_human_user.family : u.org_id == "family-org" && u.is_email_verified == false])
    error_message = "Family accounts live in the family organization and start unverified, so the invitation is sent."
  }
  assert {
    condition     = nonsensitive(zitadel_human_user.family["p1"].user_name) == "one@example.com"
    error_message = "The login name is the e-mail address."
  }
  assert {
    condition = alltrue([for u in zitadel_human_user.family :
      issensitive(u.user_name) && issensitive(u.email) && issensitive(u.first_name) && issensitive(u.last_name) && issensitive(u.display_name)
    ])
    error_message = "Every personal attribute must be sensitive: the plan is in the Job log."
  }
}

run "only_members_with_photos_true_are_granted" {
  command = plan
  plan_options {
    target = [zitadel_user_grant.photos_family]
  }
  override_resource {
    target = zitadel_project.photos
    values = { id = "photos-project" }
  }
  override_resource {
    target = zitadel_org.family
    values = { id = "family-org" }
  }
  override_resource {
    target = zitadel_project_grant.photos_family
    values = { id = "photos-grant" }
  }

  assert {
    condition     = toset(keys(zitadel_user_grant.photos_family)) == toset(["p1"])
    error_message = "Only a member whose entry says \"photos\": true may hold the Photos grant."
  }
  assert {
    condition     = zitadel_user_grant.photos_family["p1"].org_id == "family-org" && zitadel_user_grant.photos_family["p1"].project_grant_id == "photos-grant" && zitadel_user_grant.photos_family["p1"].project_id == "photos-project"
    error_message = "A family grant is made in the family organization through its project grant."
  }
}

run "only_admins_with_photos_true_are_granted" {
  command = plan
  plan_options {
    target = [zitadel_user_grant.photos_admin]
  }

  assert {
    condition     = toset(keys(zitadel_user_grant.photos_admin)) == toset(["padmin"])
    error_message = "Only a personal admin whose entry says \"photos\": true may hold the Photos grant."
  }
}

run "the_immich_client_is_confidential_and_its_secret_reaches_photos" {
  command = plan
  plan_options {
    target = [kubernetes_secret_v1_data.photos_oidc]
  }
  override_resource {
    target = zitadel_application_oidc.immich
    values = { client_id = "immich-id", client_secret = "immich-secret" }
  }

  assert {
    condition     = zitadel_application_oidc.immich.app_type == "OIDC_APP_TYPE_WEB" && zitadel_application_oidc.immich.auth_method_type == "OIDC_AUTH_METHOD_TYPE_BASIC" && zitadel_application_oidc.immich.dev_mode == false
    error_message = "Immich is a confidential web client without dev mode."
  }
  assert {
    condition     = toset(zitadel_application_oidc.immich.redirect_uris) == toset(["https://photos.mctl.ai/auth/login", "https://photos.mctl.ai/user-settings", "https://photos.mctl.ai/api/oauth/mobile-redirect"])
    error_message = "The redirect URIs are Immich's web sign-in, account linking and mobile override."
  }
  assert {
    condition     = zitadel_application_oidc.immich.back_channel_logout_uri == "https://photos.mctl.ai/api/oauth/backchannel-logout"
    error_message = "Without back-channel logout a ZITADEL sign-out leaves the Immich session."
  }
  assert {
    condition     = kubernetes_secret_v1_data.photos_oidc.metadata[0].namespace == "photos" && kubernetes_secret_v1_data.photos_oidc.metadata[0].name == "photos-oidc-zitadel"
    error_message = "The credentials go to photos/photos-oidc-zitadel, which the Job's RBAC names."
  }
  assert {
    condition     = nonsensitive(kubernetes_secret_v1_data.photos_oidc.data["client_id"]) == "immich-id" && nonsensitive(kubernetes_secret_v1_data.photos_oidc.data["client_secret"]) == "immich-secret" && length(kubernetes_secret_v1_data.photos_oidc.data) == 2
    error_message = "The Secret carries client_id and client_secret of the immich client."
  }
}

run "a_tenant_named_family_is_refused" {
  command = plan
  plan_options {
    target = [zitadel_org.family]
  }
  variables {
    tenant_users = jsonencode({
      family = jsonencode({
        x = jsonencode({ email = "x@example.com", first_name = "X", last_name = "U" })
      })
    })
  }
  expect_failures = [zitadel_org.family]
}

# The rejection runs target the users: a variable's validation is evaluated
# only when the targeted graph reads it.
run "rejects_no_members" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = "{}"
  }
  expect_failures = [var.family_users]
}

run "rejects_a_handle_that_is_not_opaque" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ anna = jsonencode({ email = "one@example.com", first_name = "A", last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "rejects_an_mctl_address" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "someone@mctl.ai", first_name = "A", last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "rejects_an_upper_case_address" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "One@example.com", first_name = "A", last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "rejects_a_malformed_address" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one", first_name = "A", last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "rejects_a_shared_address" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({
      p1 = jsonencode({ email = "one@example.com", first_name = "A", last_name = "B", photos = true })
      p2 = jsonencode({ email = "one@example.com", first_name = "C", last_name = "D", photos = false })
    })
  }
  expect_failures = [var.family_users]
}

run "rejects_an_empty_name" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = " ", last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "rejects_a_language_without_a_mail_text" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = "A", last_name = "B", photos = true, preferred_language = "de" }) })
  }
  expect_failures = [var.family_users]
}

run "rejects_a_missing_photos_flag" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = "A", last_name = "B" }) })
  }
  expect_failures = [var.family_users]
}

run "rejects_a_photos_flag_that_is_a_string" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = "A", last_name = "B", photos = "true" }) })
  }
  expect_failures = [var.family_users]
}

run "an_opted_in_admin_cannot_also_be_a_family_member" {
  command = plan
  plan_options {
    target = [zitadel_user_grant.photos_admin]
  }
  variables {
    platform_admins = jsonencode({
      padmin = jsonencode({ email = "One@example.com", first_name = "Q", last_name = "A", photos = true })
    })
  }
  expect_failures = [zitadel_user_grant.photos_admin]
}

run "rejects_a_null_email" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = null, first_name = "A", last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "rejects_a_null_first_name" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = null, last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "rejects_a_null_last_name" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = "A", last_name = null, photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "rejects_a_null_language" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = "A", last_name = "B", photos = true, preferred_language = null }) })
  }
  expect_failures = [var.family_users]
}

run "rejects_a_null_photos" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = "A", last_name = "B", photos = null }) })
  }
  expect_failures = [var.family_users]
}

run "a_family_grant_waits_for_the_gate" {
  command = plan
  plan_options {
    target = [zitadel_user_grant.photos_family]
  }
  assert {
    condition     = zitadel_trigger_actions.photos_verified_email_family.trigger_type == "TRIGGER_TYPE_PRE_USERINFO_CREATION"
    error_message = "zitadel_user_grant.photos_family must depend on zitadel_trigger_actions.photos_verified_email_family."
  }
}

run "an_admin_grant_waits_for_the_gate" {
  command = plan
  plan_options {
    target = [zitadel_user_grant.photos_admin]
  }
  assert {
    condition     = zitadel_trigger_actions.argocd_groups["MCTL"].trigger_type == "TRIGGER_TYPE_PRE_USERINFO_CREATION"
    error_message = "zitadel_user_grant.photos_admin must depend on zitadel_trigger_actions.argocd_groups."
  }
}

run "the_immich_credentials_wait_for_the_gate" {
  command = plan
  plan_options {
    target = [kubernetes_secret_v1_data.photos_oidc]
  }
  assert {
    condition     = zitadel_trigger_actions.photos_verified_email_family.trigger_type == "TRIGGER_TYPE_PRE_USERINFO_CREATION"
    error_message = "kubernetes_secret_v1_data.photos_oidc must depend on zitadel_trigger_actions.photos_verified_email_family."
  }
  assert {
    condition     = zitadel_trigger_actions.argocd_groups["MCTL"].trigger_type == "TRIGGER_TYPE_PRE_USERINFO_CREATION"
    error_message = "kubernetes_secret_v1_data.photos_oidc must depend on zitadel_trigger_actions.argocd_groups."
  }
}
