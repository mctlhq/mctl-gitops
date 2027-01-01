# The identity labs/grafana-mcp (the portal's read-only Grafana MCP server) uses
# to call Grafana in-cluster. Viewer in the Main Org: it can search dashboards and
# query datasources (Loki, VictoriaMetrics), and it cannot change anything. The
# server also runs with --disable-write, so a wider role would still not be
# reachable through its tools; Viewer keeps that true even if the flag is lost.
#
# Viewer does not see the "Internal" folder (folders.tf: Admin only), which is
# intended: that folder is for platform admins in the UI.
#
# Only the account is declared here, not its token. A token created by this
# provider would land in this root's state (a Secret in grafana-iac), and the Job
# would have to write it to Vault, which it has no access to. The token is
# created once by an admin in the UI and stored in Vault
# secret/teams/labs/grafana-mcp (docs/runbooks/grafana-mcp.md). Deleting this
# account revokes every token it has.
resource "grafana_service_account" "grafana_mcp" {
  name        = "grafana-mcp"
  role        = "Viewer"
  is_disabled = false
}
