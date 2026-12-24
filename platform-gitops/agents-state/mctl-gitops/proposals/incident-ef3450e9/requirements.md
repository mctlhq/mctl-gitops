# Requirements: incident-ef3450e9

## Incident
- ID: ba9981cd-efd8-4b98-9c49-33a4ef3450e9
- Tenant: labs
- Service: agent-worker-pa-preview
- Alert: Pod is crash looping (type pod_crashloop, severity critical)
- Created: 2026-12-23T13:21:45.34216Z

### Summary
```
Pod is crash looping.
```

## Evidence
### Labels
```
tenant: labs
service: agent-worker-pa-preview
severity: critical
type: pod_crashloop
```

### Log Snippet
```
{"time":"2026-12-23T14:07:12.073737843Z","level":"INFO","msg":"agent-worker: starting poll loop","runner":"pa","api_base_url":"http://labs-mctl-telegram-preview-base-service.labs.svc:8080","health_addr":":8080"}
{"time":"2026-12-23T14:07:12.081558818Z","level":"ERROR","msg":"pa worker: pool credential refused; stopping"}
{"time":"2026-12-23T14:07:12.08190161Z","level":"ERROR","msg":"agent-worker: fatal","err":"pa worker: pool credential refused"}
Same sequence at 14:02, 13:56, 13:51, 13:46, 13:41, 13:36, 13:31, 13:26, 13:21, 13:15. Exit code 1, BackOff x86.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
