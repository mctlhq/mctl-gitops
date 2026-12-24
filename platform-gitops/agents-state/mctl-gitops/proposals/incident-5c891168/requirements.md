# Requirements: incident-5c891168

## Incident
- ID: 574d7063-b423-492b-b79f-89f55c891168
- Tenant: labs
- Service: agent-worker-pa-preview
- Alert: generic (Deployment rollout is not progressing.)
- Created: 2026-12-23T23:50:45.467102Z

### Summary
```
Deployment rollout is not progressing.
```

## Evidence
### Labels
```
source: alertmanager
severity: warning
type: generic
```

### Log Snippet
```
{"level":"INFO","msg":"agent-worker: starting poll loop","runner":"pa","api_base_url":"http://labs-mctl-telegram-preview-base-service.labs.svc:8080","health_addr":":8080"}
{"level":"ERROR","msg":"pa worker: pool credential refused; stopping"}
{"level":"INFO","msg":"agent-worker: stopped"}
{"level":"ERROR","msg":"agent-worker: fatal","err":"pa worker: pool credential refused"}
(pattern repeats every ~5 minutes in both pods: 7b97544d55-d7shx and 65bcf88c65-ljf4k, exit code 1, BackOff x3436)
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
- WHEN the change is applied THEN labs-agent-worker-pa-preview pods stay Running without restarts.
