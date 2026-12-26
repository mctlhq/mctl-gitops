# An opt-in that is not a JSON boolean stops the run (variables.tf): read as
# "no" it would withhold or delete a grant.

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
  family_users         = jsonencode({ p1 = jsonencode({ email = "f@example.com", first_name = "F", last_name = "M", photos = true }) })
  platform_admins = jsonencode({
    admin = jsonencode({ email = "p@example.com", first_name = "P", last_name = "A" })
  })
  tenant_users = jsonencode({
    acme = jsonencode({
      auser = jsonencode({ email = "a@example.com", first_name = "A", last_name = "U" })
    })
  })
}

run "rejects_tenant_argocd_string" {
  command = plan
  plan_options {
    target = [zitadel_org.family]
  }
  variables {
    tenant_users = "{\"acme\": \"{\\\"auser\\\": \\\"{\\\\\\\"email\\\\\\\": \\\\\\\"a@example.com\\\\\\\", \\\\\\\"first_name\\\\\\\": \\\\\\\"A\\\\\\\", \\\\\\\"last_name\\\\\\\": \\\\\\\"B\\\\\\\", \\\\\\\"argocd\\\\\\\": \\\\\\\"true\\\\\\\"}\\\"}\"}"
  }
  expect_failures = [var.tenant_users]
}

run "rejects_tenant_vault_string" {
  command = plan
  plan_options {
    target = [zitadel_org.family]
  }
  variables {
    tenant_users = "{\"acme\": \"{\\\"auser\\\": \\\"{\\\\\\\"email\\\\\\\": \\\\\\\"a@example.com\\\\\\\", \\\\\\\"first_name\\\\\\\": \\\\\\\"A\\\\\\\", \\\\\\\"last_name\\\\\\\": \\\\\\\"B\\\\\\\", \\\\\\\"vault\\\\\\\": \\\\\\\"true\\\\\\\"}\\\"}\"}"
  }
  expect_failures = [var.tenant_users]
}

run "rejects_tenant_workflows_string" {
  command = plan
  plan_options {
    target = [zitadel_org.family]
  }
  variables {
    tenant_users = "{\"acme\": \"{\\\"auser\\\": \\\"{\\\\\\\"email\\\\\\\": \\\\\\\"a@example.com\\\\\\\", \\\\\\\"first_name\\\\\\\": \\\\\\\"A\\\\\\\", \\\\\\\"last_name\\\\\\\": \\\\\\\"B\\\\\\\", \\\\\\\"workflows\\\\\\\": \\\\\\\"true\\\\\\\"}\\\"}\"}"
  }
  expect_failures = [var.tenant_users]
}

run "rejects_tenant_kubectl_string" {
  command = plan
  plan_options {
    target = [zitadel_org.family]
  }
  variables {
    tenant_users = "{\"acme\": \"{\\\"auser\\\": \\\"{\\\\\\\"email\\\\\\\": \\\\\\\"a@example.com\\\\\\\", \\\\\\\"first_name\\\\\\\": \\\\\\\"A\\\\\\\", \\\\\\\"last_name\\\\\\\": \\\\\\\"B\\\\\\\", \\\\\\\"kubectl\\\\\\\": \\\\\\\"true\\\\\\\"}\\\"}\"}"
  }
  expect_failures = [var.tenant_users]
}

run "rejects_tenant_anthropic_string" {
  command = plan
  plan_options {
    target = [zitadel_org.family]
  }
  variables {
    tenant_users = "{\"acme\": \"{\\\"auser\\\": \\\"{\\\\\\\"email\\\\\\\": \\\\\\\"a@example.com\\\\\\\", \\\\\\\"first_name\\\\\\\": \\\\\\\"A\\\\\\\", \\\\\\\"last_name\\\\\\\": \\\\\\\"B\\\\\\\", \\\\\\\"anthropic\\\\\\\": \\\\\\\"true\\\\\\\"}\\\"}\"}"
  }
  expect_failures = [var.tenant_users]
}

run "rejects_admin_photos_string" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = "{\"admin\": \"{\\\"email\\\": \\\"a@example.com\\\", \\\"first_name\\\": \\\"A\\\", \\\"last_name\\\": \\\"B\\\", \\\"photos\\\": \\\"true\\\"}\"}"
  }
  expect_failures = [var.platform_admins]
}

run "rejects_admin_photos_null" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = "{\"admin\": \"{\\\"email\\\": \\\"a@example.com\\\", \\\"first_name\\\": \\\"A\\\", \\\"last_name\\\": \\\"B\\\", \\\"photos\\\": null}\"}"
  }
  expect_failures = [var.platform_admins]
}

run "rejects_admin_kubectl_string" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = "{\"admin\": \"{\\\"email\\\": \\\"a@example.com\\\", \\\"first_name\\\": \\\"A\\\", \\\"last_name\\\": \\\"B\\\", \\\"kubectl\\\": \\\"true\\\"}\"}"
  }
  expect_failures = [var.platform_admins]
}

run "rejects_admin_kubectl_tenants_string" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = "{\"admin\": \"{\\\"email\\\": \\\"a@example.com\\\", \\\"first_name\\\": \\\"A\\\", \\\"last_name\\\": \\\"B\\\", \\\"kubectl_tenants\\\": \\\"acme\\\"}\"}"
  }
  expect_failures = [var.platform_admins]
}

run "rejects_admin_kubectl_tenants_object" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = "{\"admin\": \"{\\\"email\\\": \\\"a@example.com\\\", \\\"first_name\\\": \\\"A\\\", \\\"last_name\\\": \\\"B\\\", \\\"kubectl_tenants\\\": {\\\"acme\\\": true}}\"}"
  }
  expect_failures = [var.platform_admins]
}

run "rejects_admin_kubectl_tenants_number" {
  command = plan
  plan_options {
    target = [zitadel_human_user.platform_admin]
  }
  variables {
    platform_admins = "{\"admin\": \"{\\\"email\\\": \\\"a@example.com\\\", \\\"first_name\\\": \\\"A\\\", \\\"last_name\\\": \\\"B\\\", \\\"kubectl_tenants\\\": [1]}\"}"
  }
  expect_failures = [var.platform_admins]
}
