# The key with which the MCP publisher signs the hosts that the egress proxy may
# reach for a published endpoint. Read by ESO through the SecretStore
# grant-signer in namespace mctl-mcp-runtime. Outside platform/ on purpose:
# every namespace can read platform/ through the ClusterSecretStore
# vault-backend, and whoever holds this key can widen the proxy's policy.
#
# scripts/mcp-runtime-self-service-secrets.sh applies this file and creates the
# role.

path "secret/data/mcp-runtime/grant-signer" {
  capabilities = ["read"]
}
