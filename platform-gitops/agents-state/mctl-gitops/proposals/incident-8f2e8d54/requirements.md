# Requirements: incident-8f2e8d54

## Incident
- ID: 2468fadf-2ef2-4127-8256-17aa8f2e8d54
- Tenant: platform
- Service: SharedPgRoleConnectionRefused
- Alert: SharedPgRoleConnectionRefused (alertmanager, generic, severity warning)
- Created: 2026-12-04T21:33:43Z

### Summary
```
shared-pg refused connections for role labs-kuptsi-app
```

## Evidence
### Labels
```
source: alertmanager
type: generic
tenant: platform
service: SharedPgRoleConnectionRefused
severity: warning
alertgroup: mctl.shared-pg
pg_role: labs-kuptsi-app
```

### Log Snippet
```
No logs available. mctl_get_service_logs rejected the service name
(the "service" field holds the alert name, not a workload). The only evidence
is the alert payload: Postgres logged "too many connections for role" for
labs-kuptsi-app within 30 minutes before 2026-12-04T21:33:00Z.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
