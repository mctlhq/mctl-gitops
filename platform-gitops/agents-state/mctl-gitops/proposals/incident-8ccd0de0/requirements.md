# Requirements: incident-8ccd0de0

## Incident
- ID: 51d2cee0-330b-4c30-a1bf-8cfd8ccd0de0
- Tenant: labs
- Service: agent-worker-pa-preview
- Alert: Deployment has not matched the expected number of replicas (type generic, severity warning)
- Created: 2026-12-23T13:21:45.395428Z

### Summary
```
Deployment has not matched the expected number of replicas.
```

## Evidence
### Labels
```
tenant: labs
service: agent-worker-pa-preview
severity: warning
type: generic
```

### Log Snippet
```
{"time":"2026-12-23T14:07:12.073737843Z","level":"INFO","msg":"agent-worker: starting poll loop","runner":"pa","api_base_url":"http://labs-mctl-telegram-preview-base-service.labs.svc:8080","health_addr":":8080"}
{"time":"2026-12-23T14:07:12.081558818Z","level":"ERROR","msg":"pa worker: pool credential refused; stopping"}
{"time":"2026-12-23T14:07:12.08190161Z","level":"ERROR","msg":"agent-worker: fatal","err":"pa worker: pool credential refused"}
The same start, refuse, exit sequence repeats every ~5 minutes from 13:15 to 14:07 (17 restarts, container exit code 1).
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
