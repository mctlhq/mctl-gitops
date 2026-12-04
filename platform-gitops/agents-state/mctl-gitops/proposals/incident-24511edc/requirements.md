# Requirements: incident-24511edc

## Incident
- ID: 0e9cf0c9-b61b-4489-a738-482424511edc
- Tenant: platform
- Service: MctlAgentManagedPoolWorkerDown (affected workload: labs/agent-worker-managed-preview)
- Alert: MctlAgentManagedPoolWorkerDown
- Created: 2026-12-04T12:07:34.346906Z

### Summary
```
Managed-runtime pool worker is down while managed accounts exist
```

## Evidence
### Labels
```
severity: warning
alertgroup: mctl-telegram-managed
source: alertmanager
type: generic
```

### Pod state (observed via mctl_get_service_pods)
Two pods of labs-agent-worker-managed-preview-base-service, both Running but not ready, both CrashLoopBackOff, 160+ restarts each, last exit code 1 (Error). One pod runs the image digest sha256:e6994db1..., the other sha256:aea14814...; the worker logs report versions ca919fc5... and 990f2cf2... respectively, so two ReplicaSets are both crash-looping.

### Log Snippet
```
{"level":"INFO","msg":"agent-worker: starting poll loop","version":"ca919fc56a20687fabd656fdd75ee5b4b8aa7ea4","runner":"openai","api_base_url":"http://labs-mctl-telegram-preview-base-service:8080/api/agent/v1","health_addr":":8080"}
{"level":"ERROR","msg":"agent-worker: auth failure is not recoverable by retrying, stopping poll loop","err":"agent api: 401: invalid credentials"}
{"level":"INFO","msg":"agent-worker: stopped"}
{"level":"ERROR","msg":"agent-worker: fatal","err":"agent-worker: fatal auth error, poll loop stopped"}
```
The same four-line sequence repeats on every restart (about every 5 minutes per pod) from the start of the 1h log window to 13:08:58Z.

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
