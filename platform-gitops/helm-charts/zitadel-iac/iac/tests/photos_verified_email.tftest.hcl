# The verified e-mail gate of Photos (photos-verified-email.tf).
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

run "immich_is_refused_without_a_verified_address" {
  command = plan
  plan_options {
    target = [zitadel_action.photos_verified_email, zitadel_trigger_actions.photos_verified_email_family, zitadel_trigger_actions.argocd_groups]
  }

  override_resource {
    target          = zitadel_org.family
    values          = { id = "family-org" }
  }
  override_resource {
    target          = zitadel_application_oidc.immich
    values          = { client_id = "immich-id" }
  }
  override_resource {
    target          = zitadel_action.photos_verified_email
    values          = { id = "gate" }
  }

  assert {
    condition     = toset(keys(zitadel_action.photos_verified_email)) == toset(["family", "MCTL"])
    error_message = "Every organization that can hold the Photos grant needs the gate."
  }
  assert {
    condition = alltrue([
      for action in zitadel_action.photos_verified_email :
      action.allowed_to_fail == false && strcontains(action.script, "'immich-id'") && strcontains(action.script, "isEmailVerified !== true")
    ])
    error_message = "The gate must fail closed for the immich client."
  }
  assert {
    condition     = zitadel_trigger_actions.photos_verified_email_family.trigger_type == "TRIGGER_TYPE_PRE_USERINFO_CREATION" && contains(zitadel_trigger_actions.photos_verified_email_family.action_ids, "gate")
    error_message = "The family organization must run the gate."
  }
  assert {
    condition     = contains(zitadel_trigger_actions.argocd_groups["MCTL"].action_ids, "gate") && !contains(zitadel_trigger_actions.argocd_groups["acme"].action_ids, "gate")
    error_message = "The MCTL organization, and no tenant, must run the gate."
  }
}
