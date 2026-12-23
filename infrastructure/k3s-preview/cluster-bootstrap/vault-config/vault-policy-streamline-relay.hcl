# Client certificate of the Streamline relay, and the authority's public CA.
# Read by ESO through the SecretStore streamline-vault in namespace labs. It
# grants no authority key, enrollment or database credential.
#
# Apply (before the relay is wired):
#   vault policy write streamline-relay vault-policy-streamline-relay.hcl
#   vault write auth/kubernetes/role/streamline-relay \
#     bound_service_account_names=streamline-secrets \
#     bound_service_account_namespaces=labs \
#     policies=streamline-relay \
#     ttl=1h

path "secret/data/streamline/relay-client" {
  capabilities = ["read"]
}
