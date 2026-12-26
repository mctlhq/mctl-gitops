# The passwords of the three database users of the MCP revision store. Read by ESO
# through the SecretStore mcp-store in the namespaces mctl-mcp-runtime and
# platform-db. Outside platform/ on purpose: every namespace can read platform/
# through the ClusterSecretStore vault-backend, tenant pods can reach shared-pg,
# and the publisher's password is enough to write revisions.
#
# scripts/mcp-runtime-self-service-secrets.sh applies this file and creates the
# role.

path "secret/data/mcp-runtime/database" {
  capabilities = ["read"]
}
