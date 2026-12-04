# Requirements: incident-0bd8d38d

## Incident
- ID: 8fad6a37-4c10-47d2-9b5d-6d5b0bd8d38d
- Tenant: labs
- Service: agent-worker-managed-preview
- Alert: generic (Deployment rollout is not progressing)
- Created: 2026-12-04T00:21:45.339199Z

### Summary
```
Deployment rollout is not progressing.
```

## Evidence
### Labels
```
source: alertmanager
severity: warning
status: escalated
confidence: MEDIUM
skill: crashloop
```

### Log Snippet
```
{"level":"INFO","msg":"agent-worker: starting poll loop","runner":"openai","api_base_url":"http://labs-mctl-telegram-preview-base-service:8080/api/agent/v1"}
{"level":"ERROR","msg":"agent-worker: auth failure is not recoverable by retrying, stopping poll loop","err":"agent api: 401: invalid credentials"}
{"level":"INFO","msg":"agent-worker: stopped"}
{"level":"ERROR","msg":"agent-worker: fatal","err":"agent-worker: fatal auth error, poll loop stopped"}
```
Incident analysis also reported 13 and 10 restarts on two pods and BackOff x426.

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
