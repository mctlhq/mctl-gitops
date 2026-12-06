# Requirements: incident-3ddc744e

## Incident
- ID: 36706b37-ddef-4006-b86d-6ecf3ddc744e
- Tenant: labs
- Service: agent-worker-managed-preview
- Alert: argocd_app_degraded
- Created: 2026-12-03T23:51:52.401894Z

### Summary
```
ArgoCD app labs-agent-worker-managed-preview health: Degraded
```

## Evidence
### Labels
```
source: polling
severity: warning
type: argocd_app_degraded
```

### Log Snippet
```
{"level":"INFO","msg":"agent-worker: starting poll loop","version":"990f2cf2f15b11741058f6de56f190add4d974bc","runner":"openai","api_base_url":"http://labs-mctl-telegram-preview-base-service:8080/api/agent/v1","health_addr":":8080"}
{"level":"ERROR","msg":"agent-worker: auth failure is not recoverable by retrying, stopping poll loop","err":"agent api: 401: invalid credentials"}
{"level":"INFO","msg":"agent-worker: stopped"}
{"level":"ERROR","msg":"agent-worker: fatal","err":"agent-worker: fatal auth error, poll loop stopped"}
```
Pattern repeats every ~5 minutes (restart backoff) on both pods, through 2026-12-04T01:11Z. Earlier analysis: 7 restarts per pod, exit code 1, BackOff x146.

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
- WHEN the worker starts THEN it authenticates to the agent API without a 401 and does not exit.
