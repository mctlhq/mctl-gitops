# Requirements: incident-afb47525

## Incident
- ID: 321f9f47-ee70-4cf7-b74a-22baafb47525
- Tenant: labs
- Service: labs-agent-worker-managed-preview
- Alert: argocd_app_degraded
- Created: 2026-12-04T00:36:20.363994Z

### Summary
```
ArgoCD application labs-agent-worker-managed-preview has been Degraded for 30m
```

## Evidence
### Labels
```
source: alertmanager
severity: warning
status: escalated
confidence: LOW
```

### Log Snippet
```
{"level":"INFO","msg":"agent-worker: starting poll loop","runner":"openai","api_base_url":"http://labs-mctl-telegram-preview-base-service:8080/api/agent/v1"}
{"level":"ERROR","msg":"agent-worker: auth failure is not recoverable by retrying, stopping poll loop","err":"agent api: 401: invalid credentials"}
{"level":"INFO","msg":"agent-worker: stopped"}
{"level":"ERROR","msg":"agent-worker: fatal","err":"agent-worker: fatal auth error, poll loop stopped"}
```
(Logs fetched at 2026-12-04T01:11Z; the same 4-line cycle repeats about every 5 minutes for both live pods.)

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
