# Requirements: incident-c8cbf36a

## Incident
- ID: 021863cb-d834-4675-adc7-60fec8cbf36a
- Tenant: labs
- Service: labs-pa-server
- Alert: argocd_app_degraded
- Created: 2026-12-03T01:02:20.446299Z

### Summary
```
ArgoCD application labs-pa-server OutOfSync for 1h
```

## Evidence
### Labels
```
source: alertmanager
severity: warning
type: argocd_app_degraded
mctl-agent analysis: ArgoCD app is OutOfSync but healthy; skill argocd_drift gave LOW-confidence diagnosis, fixable=false
```

### Log Snippet
```
(no log lines returned for labs/pa-server in the last 1h; labs/labs-pa-server is not a known service name in the workspace)
```

Observed state: ArgoCD app labs-pa-server (project apps, dest namespace labs) is Healthy and OutOfSync, with an empty revision, as of 2026-12-03T02:09:10Z (still OutOfSync after about 1h).

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
