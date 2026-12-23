# Tasks: incident-81cffae1

1. [ ] Read platform-gitops/services/labs/grafana-mcp/values.yaml; confirm the externalSecret reference to Vault key teams/labs/grafana-mcp and secret grafana-mcp-secrets.
2. [ ] If the service is not intended to be live, scale it to 0 replicas (or remove the mcp-grafana container and externalSecret); never add credential values.
3. [ ] If it is intended to be live, change nothing in values.yaml and state in the PR description that a human must populate Vault path teams/labs/grafana-mcp.
4. [ ] Verify the change looks correct. Prefer coordinating with the sibling proposal incident-0a3e5cb1 (same fix) to avoid duplicate PRs.
