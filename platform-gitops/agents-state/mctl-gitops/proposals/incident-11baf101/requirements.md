# Requirements: incident-11baf101

## Incident
- ID: db51976e-71e2-4f05-9227-b68b11baf101
- Tenant: labs
- Service: agent-worker-pa-preview
- Alert: argocd_app_degraded
- Created: 2026-12-23T23:21:52.748951Z

### Summary
```
ArgoCD app labs-agent-worker-pa-preview health: Degraded
```

## Evidence
### Labels
```
source: polling
severity: warning
type: argocd_app_degraded
```

### Log Snippet
```
{"level":"INFO","msg":"agent-worker: starting poll loop","runner":"pa","api_base_url":"http://labs-mctl-telegram-preview-base-service.labs.svc:8080","health_addr":":8080"}
{"level":"ERROR","msg":"pa worker: pool credential refused; stopping"}
{"level":"INFO","msg":"agent-worker: stopped"}
{"level":"ERROR","msg":"agent-worker: fatal","err":"pa worker: pool credential refused"}
(same crashloop as incident 574d7063-b423-492b-b79f-89f55c891168; see proposal incident-5c891168)
```

## Acceptance Criteria
- WHEN the change is applied THEN the ArgoCD app labs-agent-worker-pa-preview becomes Healthy.
