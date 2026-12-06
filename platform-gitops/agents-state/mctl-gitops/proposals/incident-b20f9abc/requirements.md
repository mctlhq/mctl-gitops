# Requirements: incident-b20f9abc

## Incident
- ID: ca494f2b-86eb-404e-8e2e-1886b20f9abc
- Tenant: labs
- Service: agent-worker-managed-preview
- Alert: generic (Deployment has not matched the expected number of replicas)
- Created: 2026-12-03T23:53:45.333733Z

### Summary
```
Deployment has not matched the expected number of replicas.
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
{"level":"ERROR","msg":"agent-worker: auth failure is not recoverable by retrying, stopping poll loop","err":"agent api: 401: invalid credentials"}
{"level":"ERROR","msg":"agent-worker: fatal","err":"agent-worker: fatal auth error, poll loop stopped"}
```
Incident analysis also reported 8 and 7 restarts and BackOff x146.

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
