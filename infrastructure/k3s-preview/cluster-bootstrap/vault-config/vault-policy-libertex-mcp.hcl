# Transit policy of admins/libertex-mcp. Libertex sessions stored in
# Postgres are encrypted with the derived transit key
# libertex-transit/libertex-session (context = libertex-mcp/session/v1|<owner>).
# Only this policy can encrypt or decrypt with it.
#
# Bound to the Kubernetes auth role libertex-mcp, which only the
# ServiceAccount admins-libertex-mcp in namespace admins can log in as
# (platform-gitops/bootstrap/templates/system/admins-libertex-mcp-rbac.yaml).
#
# encrypt and decrypt only: no read of the key, no rotate, no export, no
# config, no other key. Apply: see README.md, "libertex-mcp (Libertex session transit)".
#   vault policy write libertex-mcp vault-policy-libertex-mcp.hcl

path "libertex-transit/encrypt/libertex-session" {
  capabilities = ["update"]
}

path "libertex-transit/decrypt/libertex-session" {
  capabilities = ["update"]
}
