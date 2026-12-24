# Bootstrap only after approval. Verify both names are unused before creating.
#   vault policy write cnpg-postgres-backup vault-policy-cnpg-postgres-backup.hcl
#   vault write auth/kubernetes/role/cnpg-postgres-backup \
#     bound_service_account_names=cnpg-postgres-backup \
#     bound_service_account_namespaces=platform-db \
#     policies=cnpg-postgres-backup ttl=1h
# Keep this credential outside platform/* (readable by the cluster-wide store).
path "secret/data/backups/postgres-backup" {
  capabilities = ["read"]
}
