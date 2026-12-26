# The instance restrictions in instance_restrictions.tf, run in CI
# (`tofu test`) against mocked providers: nothing here talks to ZITADEL or
# Kubernetes. The plan targets this resource only, because the root's import
# blocks crash OpenTofu's mock providers.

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
  tenant_users = "{\"erpact\": \"{\\\"tuser\\\": \\\"{\\\\\\\"email\\\\\\\": \\\\\\\"t@example.com\\\\\\\", \\\\\\\"first_name\\\\\\\": \\\\\\\"T\\\\\\\", \\\\\\\"last_name\\\\\\\": \\\\\\\"U\\\\\\\"}\\\"}\"}"
  platform_admins = jsonencode({
    admin = jsonencode({ email = "a@example.com", first_name = "A", last_name = "B" })
  })
  smtp_password        = "test"
  family_synced_at     = "2999-01-01T00:00:00Z"
  family_users         = jsonencode({ p1 = jsonencode({ email = "f@example.com", first_name = "F", last_name = "M", photos = true }) })
  customers_github_idp = jsonencode({ client_id = "test-id", client_secret = "test-secret" })
}

run "organizations_come_from_this_repo_only" {
  command = plan
  plan_options {
    target = [zitadel_instance_restrictions.default]
  }
  assert {
    condition     = zitadel_instance_restrictions.default.disallow_public_org_registration == true
    error_message = "Public organization registration must stay disallowed (instance_restrictions.tf)."
  }
}
