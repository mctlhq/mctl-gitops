# Bootstrap only after approval. Verify both names are unused before creating.
#   vault policy write photos-offsite vault-policy-photos-offsite.hcl
#   vault write auth/kubernetes/role/photos-offsite \
#     bound_service_account_names=photos-offsite \
#     bound_service_account_namespaces=photos \
#     policies=photos-offsite ttl=1h
# Keep this credential outside platform/* (readable by the cluster-wide store).
path "secret/data/backups/photos-offsite" {
  capabilities = ["read"]
}
