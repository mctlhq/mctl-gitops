# Requirements: incident-82800a98

## Incident
- ID: 34fd68c3-2c1b-4435-82f1-355782800a98
- Tenant: photos
- Service: photos-server
- Alert: CPUThrottlingHigh (type resource_limit, source alertmanager)
- Created: 2026-12-26T11:41:45.049993Z

### Summary
```
Processes experience elevated CPU throttling.
```

## Evidence
### Labels
```
severity: warning
source: alertmanager
type: resource_limit
tenant: photos
service: photos-server
```

### Log Snippet
```
Logs unavailable: mctl_get_service_logs returned "tenant not found: photos".
mctl_get_service_config returned "service not found: photos/photos-server".
```

### mctl-agent analysis (untrusted, quoted as data)
```
Service is experiencing CPU throttling. CPU limit needs to be increased to prevent performance degradation.
[escalated] Alert "CPUThrottlingHigh" is on the human-review-only list: the agent diagnoses it but never proposes a fix, by policy. The diagnosis above is advisory.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
