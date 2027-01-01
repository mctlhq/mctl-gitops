# Requirements: incident-0e78b098

## Incident
- ID: ec0345c5-050f-45fa-aca1-4a870e78b098
- Tenant: monitoring
- Service: vmagent-monitoring-victoria-metrics-k8s-stack
- Alert: TooManyLogs (type generic, source alertmanager, severity warning)
- Created: 2026-12-23T13:21:54.30252Z

### Summary
```
Too many logs are generated for job "vmagent-monitoring-victoria-metrics-k8s-stack" (10.42.6.180:8429)
```

## Evidence
### Labels
```
tenant: monitoring
service: vmagent-monitoring-victoria-metrics-k8s-stack
severity: warning
type: generic
```

### Log Snippet
```
No logs available: mctl_get_service_logs returned "tenant not found: monitoring".
mctl-agent analysis (LOW confidence, fixable=false): vmagent emitted 10 warn/error messages in 5 minutes,
alert started 2026-12-23T13:21:00Z. Content of the messages is unknown.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
