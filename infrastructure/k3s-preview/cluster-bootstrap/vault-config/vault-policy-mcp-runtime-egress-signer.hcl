# The key with which the MCP runtime signs its calls to the egress proxy. Read
# by ESO through the SecretStore egress-signer in namespace mctl-mcp-runtime.
# The prefix mcp-runtime/ is outside platform/ on purpose: every namespace can
# read platform/ through the ClusterSecretStore vault-backend.
#
# scripts/mcp-runtime-egress-key.sh applies this file and creates the role.

path "secret/data/mcp-runtime/egress-signer" {
  capabilities = ["read"]
}
