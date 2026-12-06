# Requirements: incident-18d80957

## Incident
- ID: 08173656-79be-4494-8c5b-418718d80957
- Tenant: labs
- Service: mctl-alice
- Alert: argocd_app_degraded (source: polling)
- Created: 2026-12-04T16:16:53Z

### Summary
```
ArgoCD app labs-mctl-alice health: Degraded
```

## Evidence
### Labels
```
source: polling
type: argocd_app_degraded
severity: warning
tenant: labs
service: mctl-alice
```

### Log Snippet
```
Pod labs-mctl-alice-base-service-58d65cc7f7-mwzkj is Running/ready, 0 restarts, image tag 2.22.0, created 2026-12-04T16:14:55Z.
Last 50 log lines are only http access logs, no errors.
ArgoCD app labs-mctl-alice: syncStatus=Synced, health=Degraded
ArgoCD message: Caused by external-secrets.io/ExternalSecret:labs/labs-mctl-alice-watchdog
```

## Acceptance Criteria
- WHEN the change is applied THEN ArgoCD app labs-mctl-alice reports Healthy.
- WHEN the change is applied THEN the degraded-app alert stops firing for labs/mctl-alice.
