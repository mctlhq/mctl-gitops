# Streamline access-decision process: its TLS material, enrollment and reader
# DSN. Read by ESO through the SecretStore streamline-vault in namespace
# mctl-streamline-authority. Data only, these three entries and nothing else.
#
# Apply (before streamlineAuthority.enabled):
#   vault policy write streamline-authority vault-policy-streamline-authority.hcl
#   vault write auth/kubernetes/role/streamline-authority \
#     bound_service_account_names=streamline-secrets \
#     bound_service_account_namespaces=mctl-streamline-authority \
#     policies=streamline-authority \
#     ttl=1h

path "secret/data/streamline/authority-tls" {
  capabilities = ["read"]
}

path "secret/data/streamline/enrollment" {
  capabilities = ["read"]
}

path "secret/data/streamline/reader" {
  capabilities = ["read"]
}
