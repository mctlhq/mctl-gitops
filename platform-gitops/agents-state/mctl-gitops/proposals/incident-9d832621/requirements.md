# Requirements: incident-9d832621

## Incident
- ID: 57b905ac-35fd-4efc-a5b2-7aba9d832621
- Tenant: photos
- Service: photos-server
- Alert: CPUThrottlingHigh (type resource_limit)
- Created: 2026-12-29T19:31:45Z

### Summary
```
Processes experience elevated CPU throttling.
```

## Evidence
### Labels
```
source: alertmanager
severity: warning
type: resource_limit
```

### Log Snippet
```
No logs available: mctl_get_service_logs returned "tenant not found: photos".
mctl_get_service_config returned "service not found: photos/photos-server".
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
