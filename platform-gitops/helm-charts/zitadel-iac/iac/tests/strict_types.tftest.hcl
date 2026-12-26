# Every string field of every Vault-backed input is a real JSON string, every
# record an object, every tenant non-empty (variables.tf). The table is fields
# x bad values, one run per cell (expect_failures takes one input per run).
# Each field gets a boolean (what trimspace would coerce) and a null; one field
# per input also gets the other types.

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
  customers_google_idp = jsonencode({ client_id = "g-id", client_secret = "g-secret" })
  family_synced_at     = "2999-01-01T00:00:00Z"
  family_users         = jsonencode({ p1 = jsonencode({ email = "f@example.com", first_name = "F", last_name = "M", photos = true }) })
  platform_admins      = jsonencode({ admin = jsonencode({ email = "p@example.com", first_name = "P", last_name = "A" }) })
  tenant_users         = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = "a@example.com", first_name = "A", last_name = "U" }) }) })
}

run "tenant_email_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = false, first_name = "A", last_name = "B" }) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_email_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = null, first_name = "A", last_name = "B" }) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_first_name_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = "a@example.com", first_name = false, last_name = "B" }) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_first_name_number" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = "a@example.com", first_name = 7, last_name = "B" }) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_first_name_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = "a@example.com", first_name = null, last_name = "B" }) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_first_name_object" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = "a@example.com", first_name = {}, last_name = "B" }) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_first_name_list" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = "a@example.com", first_name = ["x"], last_name = "B" }) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_last_name_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = "a@example.com", first_name = "A", last_name = false }) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_last_name_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = "a@example.com", first_name = "A", last_name = null }) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_preferred_language_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", preferred_language = false }) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_preferred_language_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", preferred_language = null }) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_github_login_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", github_login = false }) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_github_login_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", github_login = null }) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_record_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode(false) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_record_number" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode(7) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_record_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode(null) }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_record_string" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode("x") }) })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_record_list" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode({ auser = jsonencode([]) }) })
  }
  expect_failures = [var.tenant_users]
}

run "admin_email_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = false, first_name = "A", last_name = "B" }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_email_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = null, first_name = "A", last_name = "B" }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_first_name_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = false, last_name = "B" }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_first_name_number" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = 7, last_name = "B" }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_first_name_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = null, last_name = "B" }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_first_name_object" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = {}, last_name = "B" }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_first_name_list" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = ["x"], last_name = "B" }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_last_name_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = false }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_last_name_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = null }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_preferred_language_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", preferred_language = false }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_preferred_language_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", preferred_language = null }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_username_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", username = false }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_username_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", username = null }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_github_login_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", github_login = false }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_github_login_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", github_login = null }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_record_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode(false) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_record_number" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode(7) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_record_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode(null) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_record_string" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode("x") })
  }
  expect_failures = [var.platform_admins]
}

run "admin_record_list" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode([]) })
  }
  expect_failures = [var.platform_admins]
}

run "family_email_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = false, first_name = "A", last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "family_email_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = null, first_name = "A", last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "family_first_name_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = false, last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "family_first_name_number" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = 7, last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "family_first_name_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = null, last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "family_first_name_object" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = {}, last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "family_first_name_list" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = ["x"], last_name = "B", photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "family_last_name_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = "A", last_name = false, photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "family_last_name_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = "A", last_name = null, photos = true }) })
  }
  expect_failures = [var.family_users]
}

run "family_preferred_language_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = "A", last_name = "B", photos = true, preferred_language = false }) })
  }
  expect_failures = [var.family_users]
}

run "family_preferred_language_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode({ email = "one@example.com", first_name = "A", last_name = "B", photos = true, preferred_language = null }) })
  }
  expect_failures = [var.family_users]
}

run "family_record_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode(false) })
  }
  expect_failures = [var.family_users]
}

run "family_record_number" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode(7) })
  }
  expect_failures = [var.family_users]
}

run "family_record_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode(null) })
  }
  expect_failures = [var.family_users]
}

run "family_record_string" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode("x") })
  }
  expect_failures = [var.family_users]
}

run "family_record_list" {
  command = plan
  plan_options {
    target = [zitadel_human_user.family]
  }
  variables {
    family_users = jsonencode({ p1 = jsonencode([]) })
  }
  expect_failures = [var.family_users]
}

run "admin_kubectl_tenants_item_bool" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", kubectl_tenants = [false] }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_kubectl_tenants_item_number" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", kubectl_tenants = [7] }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_kubectl_tenants_item_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", kubectl_tenants = [null] }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_kubectl_tenants_item_object" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", kubectl_tenants = [{}] }) })
  }
  expect_failures = [var.platform_admins]
}

run "admin_kubectl_tenants_item_list" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = jsonencode({ admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", kubectl_tenants = [["x"]] }) })
  }
  expect_failures = [var.platform_admins]
}

run "tenant_payload_empty_object" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = "{}" })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_payload_empty_list" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = "[]" })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_payload_empty_string" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = "" })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_payload_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = "null" })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_payload_string" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = jsonencode("x") })
  }
  expect_failures = [var.tenant_users]
}

run "tenant_payload_number" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant]
  }
  variables {
    tenant_users = jsonencode({ acme = "7" })
  }
  expect_failures = [var.tenant_users]
}

run "github_idp_client_id_bool" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_github_idp = jsonencode({ client_id = false, client_secret = "s" })
  }
  expect_failures = [var.customers_github_idp]
}

run "github_idp_client_id_number" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_github_idp = jsonencode({ client_id = 7, client_secret = "s" })
  }
  expect_failures = [var.customers_github_idp]
}

run "github_idp_client_id_null" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_github_idp = jsonencode({ client_id = null, client_secret = "s" })
  }
  expect_failures = [var.customers_github_idp]
}

run "github_idp_client_id_object" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_github_idp = jsonencode({ client_id = {}, client_secret = "s" })
  }
  expect_failures = [var.customers_github_idp]
}

run "github_idp_client_id_list" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_github_idp = jsonencode({ client_id = ["x"], client_secret = "s" })
  }
  expect_failures = [var.customers_github_idp]
}

run "github_idp_client_secret_bool" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_github_idp = jsonencode({ client_id = "i", client_secret = false })
  }
  expect_failures = [var.customers_github_idp]
}

run "github_idp_client_secret_null" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_github_idp = jsonencode({ client_id = "i", client_secret = null })
  }
  expect_failures = [var.customers_github_idp]
}

run "google_idp_client_id_bool" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_google_idp = jsonencode({ client_id = false, client_secret = "s" })
  }
  expect_failures = [var.customers_google_idp]
}

run "google_idp_client_id_number" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_google_idp = jsonencode({ client_id = 7, client_secret = "s" })
  }
  expect_failures = [var.customers_google_idp]
}

run "google_idp_client_id_null" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_google_idp = jsonencode({ client_id = null, client_secret = "s" })
  }
  expect_failures = [var.customers_google_idp]
}

run "google_idp_client_id_object" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_google_idp = jsonencode({ client_id = {}, client_secret = "s" })
  }
  expect_failures = [var.customers_google_idp]
}

run "google_idp_client_id_list" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_google_idp = jsonencode({ client_id = ["x"], client_secret = "s" })
  }
  expect_failures = [var.customers_google_idp]
}

run "google_idp_client_secret_bool" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_google_idp = jsonencode({ client_id = "i", client_secret = false })
  }
  expect_failures = [var.customers_google_idp]
}

run "google_idp_client_secret_null" {
  command = plan
  plan_options {
    target = [zitadel_login_policy.customers]
  }
  variables {
    customers_google_idp = jsonencode({ client_id = "i", client_secret = null })
  }
  expect_failures = [var.customers_google_idp]
}

# The table can only mean something if well-formed records pass.
run "well_formed_records_are_accepted" {
  command = plan
  plan_options {
    target = [zitadel_human_user.tenant, zitadel_human_user.platform_admin, zitadel_human_user.family]
  }
  variables {
    tenant_users    = jsonencode({ acme = jsonencode({ auser = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B", preferred_language = "ru", github_login = "a-user" }) }) })
    platform_admins = jsonencode({ admin = jsonencode({ email = "p@example.com", first_name = "P", last_name = "A", preferred_language = "en", username = "padmin", github_login = "p-admin", kubectl_tenants = ["acme"] }) })
    family_users    = jsonencode({ p1 = jsonencode({ email = "f@example.com", first_name = "F", last_name = "M", preferred_language = "ru", photos = false }) })
  }
  assert {
    condition     = length(zitadel_human_user.tenant) == 1 && length(zitadel_human_user.platform_admin) == 1 && length(zitadel_human_user.family) == 1
    error_message = "Well-formed records must plan one user each."
  }
}
