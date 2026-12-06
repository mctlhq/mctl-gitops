# Transit policy of the production Personal Assistant in mctl-telegram
# (mctlhq/mctl-telegram#1539, threat model T3). Each linked account's OAuth
# token is sealed with its own DEK; the DEK is wrapped by the non-exportable
# transit key pa-connections. Only this policy can wrap or unwrap with it.
#
# Bound to the Kubernetes auth role `pa-telegram`, which only the
# ServiceAccount `labs-mctl-telegram-pa` in namespace `labs` can log in as
# (platform-gitops/bootstrap/templates/system/labs-mctl-telegram-pa-rbac.yaml).
#
# encrypt and decrypt only: no read of the key, no rotate, no export, no
# config, no other key. Apply: see README.md, "pa-telegram (PA transit KEK)".
#   vault policy write pa-telegram vault-policy-pa-telegram.hcl

path "transit/encrypt/pa-connections" {
  capabilities = ["update"]
}

path "transit/decrypt/pa-connections" {
  capabilities = ["update"]
}
