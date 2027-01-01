# Instance-wide restrictions (#1520). An organization is created by this repo
# (tenants.tf, customers.tf), never through a public form. allow_register in
# login_policy.tf covers user accounts only; this is the switch for
# organizations.
#
# No import block: the provider's create is an update of the one instance
# record. allowed_languages is left out on purpose: unset, it is not sent,
# and every language stays allowed. Deleting this resource does not undo it.
resource "zitadel_instance_restrictions" "default" {
  disallow_public_org_registration = true
}
