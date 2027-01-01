# Design: incident-0a3e5cb1

## Diagnosis
All grafana-mcp incidents in tenant labs share one root cause (related incidents: 12bb4c18, bcf9a88d, 193209da, 9bbe36ef, 5b09f278). The pod runs two containers: base-service (envoy sidecar proxy) and mcp-grafana. The mcp-grafana container is stuck in CreateContainerConfigError because Kubernetes secret "grafana-mcp-secrets" does not exist. That secret is produced by the ExternalSecret labs-grafana-mcp-base-service, which fails with "error retrieving secret at .data[0], key: teams/labs/grafana-mcp, err: Secret does not exist" - the Vault path teams/labs/grafana-mcp has never been populated. Because mcp-grafana never starts, the envoy startup probe gets HTTP 503 from the upstream, the kubelet kills envoy, and envoy exits with code 0 on SIGTERM (reason Completed). This is the "crash loop" with no error line. The crashloop skill saw only the envoy symptom, and the argocd skill had no signature for a missing-secret cause. The base-service envoy itself is healthy; the exit code 0 and log warnings are not the defect.

## Proposed Fix
The defect is missing data in Vault, not a chart value. Incident text did not request any change; this diagnosis is based only on pod state, namespace events and logs.

1. Read platform-gitops/services/labs/grafana-mcp/values.yaml (or the equivalent path for the labs/grafana-mcp service) and confirm the externalSecret / secretEnv entries that reference Vault key teams/labs/grafana-mcp and the secret name grafana-mcp-secrets, and the property keys mcp-grafana needs (typically GRAFANA_URL and GRAFANA_SERVICE_ACCOUNT_TOKEN; verify against the values file).
2. If grafana-mcp is not meant to be running yet (no Grafana credentials exist), set the service to be inactive: scale replicas to 0 or remove the mcp-grafana container and externalSecret reference from values.yaml so the Application becomes Healthy. Do NOT invent or commit credential values.
3. If it should run, a human must write the credentials to Vault at teams/labs/grafana-mcp. The implementer cannot do this; record it in the PR description as a required manual step, and leave values.yaml unchanged.

Choose option 2 only if values.yaml shows no evidence the service is intended to be live; otherwise open the PR as a documentation-only note requesting the Vault secret.

## Scope
Minimal. Only touch the single field or rule that causes this specific alert. Never write secret values into git.

## Confidence: LOW
The values file was not read by this responder; the exact secret keys and whether the service should be live are unverified. Verify before applying.
