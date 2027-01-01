# Requirements: incident-f5a4edb8

## Incident
- ID: 7914ec09-0efe-42cc-8917-b073f5a4edb8
- Tenant: photos
- Service: photos-server
- Alert: CPUThrottlingHigh (type resource_limit)
- Created: 2026-12-31T23:35:45.290047Z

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
tenant: photos
service: photos-server
```

### Log Snippet
```
No logs available: mctl_get_service_logs returned "tenant not found: photos".
mctl_get_service_config returned "service not found: photos/photos-server".
```

### Prior analysis (mctl-agent, advisory only)
```
Service is experiencing CPU throttling. CPU limit needs to be increased to prevent performance degradation.
[escalated] Alert "CPUThrottlingHigh" is on the human-review-only list: the agent diagnoses it but never proposes a fix, by policy.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
