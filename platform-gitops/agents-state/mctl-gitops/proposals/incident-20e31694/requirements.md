# Requirements: incident-20e31694

## Incident
- ID: 95424b77-f4e5-43b5-ba6a-b94b20e31694
- Tenant: labs
- Service: (empty in ticket; alert labels name labs-agent-worker-pa-preview-base-service)
- Alert: TargetDown (type generic, severity warning)
- Created: 2026-12-23T13:16:50.035989Z

### Summary
```
One or more targets are unreachable.
```

## Evidence
### Labels
```
tenant: labs
service: 
severity: warning
type: generic
job: labs-agent-worker-pa-preview-base-service
```

### Log Snippet
```
Logs of labs/agent-worker-pa-preview (the service the alert job maps to):
{"time":"2026-12-23T14:07:12.081558818Z","level":"ERROR","msg":"pa worker: pool credential refused; stopping"}
{"time":"2026-12-23T14:07:12.08190161Z","level":"ERROR","msg":"agent-worker: fatal","err":"pa worker: pool credential refused"}
The pod restarts every ~5 minutes with exit code 1.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
