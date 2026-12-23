# Password of the shared-pg managed role streamline_authority_reader. Read by
# ESO through the SecretStore streamline-db-creds in namespace platform-db.
#
# Apply (before the role and its ExternalSecret are merged):
#   vault policy write streamline-db-creds vault-policy-streamline-db-creds.hcl
#   vault write auth/kubernetes/role/streamline-db-creds \
#     bound_service_account_names=streamline-db-creds \
#     bound_service_account_namespaces=platform-db \
#     policies=streamline-db-creds \
#     ttl=1h

path "secret/data/streamline/reader" {
  capabilities = ["read"]
}
