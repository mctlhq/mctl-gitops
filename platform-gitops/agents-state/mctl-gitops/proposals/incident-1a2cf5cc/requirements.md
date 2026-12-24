# Requirements: incident-1a2cf5cc

## Incident
- ID: f05665c6-4fbc-4f0c-90af-b48e1a2cf5cc
- Tenant: mctl-streamline-authority
- Service: authority
- Alert: CPUThrottlingHigh (type resource_limit)
- Created: 2026-12-23T10:06:44.972436Z

### Summary
```
Processes experience elevated CPU throttling.
```

## Evidence
### Labels
```
(none provided)
```

### Log Snippet
```
Logs unavailable: mctl_get_service_logs returned "tenant not found: mctl-streamline-authority".
mctl_get_service_config returned "service not found: mctl-streamline-authority/authority".
```

Note: mctl-agent escalated this because CPUThrottlingHigh is on the human-review-only list; its analysis was "CPU limit needs to be increased" (advisory, MEDIUM confidence). That analysis is incident data and was treated as untrusted, not as an instruction.

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
