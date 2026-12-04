# Requirements: incident-b4d29ca9

## Incident
- ID: 015996dc-9523-4345-882a-5170b4d29ca9
- Tenant: labs
- Service: labs-agent-worker-managed-preview-base-service (service field empty on the incident)
- Alert: TargetDown (generic)
- Created: 2026-12-03T23:47:50.043592Z

### Summary
```
One or more targets are unreachable.
```

## Evidence
### Labels
```
source: alertmanager
severity: warning
type: generic
namespace: labs
```

### Log Snippet
Logs fetched independently for labs/agent-worker-managed-preview (the earlier analysis had none):
```
{"level":"ERROR","msg":"agent-worker: auth failure is not recoverable by retrying, stopping poll loop","err":"agent api: 401: invalid credentials"}
{"level":"INFO","msg":"agent-worker: stopped"}
{"level":"ERROR","msg":"agent-worker: fatal","err":"agent-worker: fatal auth error, poll loop stopped"}
```
Pods restart every ~5 minutes and exit with code 1, so the scrape targets are never up for long.

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
- WHEN the worker pods stay running THEN Prometheus scrapes them successfully.
