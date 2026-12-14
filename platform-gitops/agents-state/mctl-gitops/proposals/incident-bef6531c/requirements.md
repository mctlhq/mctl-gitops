# Requirements: incident-bef6531c

## Incident
- ID: de2b60c1-ad04-49a8-a124-fe0dbef6531c
- Tenant: labs
- Service: mctl-alice
- Alert: argocd_app_degraded
- Created: 2026-12-13T23:46:53.13979Z

### Summary
```
ArgoCD app labs-mctl-alice health: Degraded
```

## Evidence
### Labels
```
source: polling
severity: warning
status: escalated
confidence: LOW
```

### Log Snippet
```
Duplicate of incident 2a33a9b0-8299-4b01-9cf7-f2bb6ea15b71 (same ArgoCD app labs-mctl-alice).
Service logs show only healthy traffic; pod Running/ready, 0 restarts.
ArgoCD status: health=Degraded, sync=Synced, message="Caused by external-secrets.io/ExternalSecret:labs/labs-mctl-alice-dialogs"
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
