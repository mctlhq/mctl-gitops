# Design: incident-1b33d9f1

## Diagnosis
All grafana-mcp incidents in tenant labs share one root cause (related incidents: c9e74217, 12bb4c18, 193209da, 9bbe36ef, 5b09f278). The pod runs two containers: base-service (envoy sidecar proxy) and mcp-grafana. The mcp-grafana container is stuck in CreateContainerConfigError because Kubernetes secret "grafana-mcp-secrets" does not exist. The ExternalSecret labs-grafana-mcp-base-service fails with "key: teams/labs/grafana-mcp, err: Secret does not exist" - the Vault path was never populated. The pod therefore never becomes Ready, so the Deployment never reaches its expected replica count. The envoy sidecar fails its startup probe (HTTP 503) and restarts, which is a symptom only.

## Proposed Fix
The defect is missing data in Vault, not a chart value. Incident text did not request any change; this diagnosis is based only on pod state, namespace events and logs.

1. Read platform-gitops/services/labs/grafana-mcp/values.yaml and confirm the externalSecret entries referencing Vault key teams/labs/grafana-mcp and secret name grafana-mcp-secrets.
2. If grafana-mcp is not meant to be live (no Grafana credentials exist), scale it to 0 replicas or remove the mcp-grafana container and externalSecret reference. Do NOT invent or commit credential values.
3. If it should run, a human must write the credentials to Vault at teams/labs/grafana-mcp. Record this as a required manual step in the PR description and leave values.yaml unchanged.

## Scope
Minimal. Only touch the single field or rule that causes this specific alert. Never write secret values into git.

## Confidence: LOW
The values file was not read by this responder; whether the service should be live is unverified. Verify before applying.
