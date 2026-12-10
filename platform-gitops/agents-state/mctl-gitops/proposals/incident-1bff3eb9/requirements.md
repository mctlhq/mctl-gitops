# Requirements: incident-1bff3eb9

## Incident
- ID: 9f1fc024-f1ab-461a-aede-f5c61bff3eb9
- Tenant: labs
- Service: pelican-proxy-staging
- Alert: KubeDeploymentReplicasMismatch (type: generic, source: alertmanager)
- Created: 2026-12-09T22:24:45.369713Z

### Summary
```
Deployment has not matched the expected number of replicas.
```

## Evidence
### Labels
```
tenant: labs
service: pelican-proxy-staging
severity: warning
source: alertmanager
```

### Log Snippet
```
[refresher] refresh_token grant failed: non-JSON token response: <!DOCTYPE html>
[refresher] silent renew failed: silent renew did not reach callback (500)
[refresher] performing full login
[refresher] refresh failed: unexpected 500 fetching login form
(sequence repeats every 60s, still occurring at 2026-12-09T23:11:04Z)
[r2] seeded 3184 items from R2 (age 3.3h)
```

## Acceptance Criteria
- WHEN the upstream login/token endpoint is healthy and credentials are valid THEN the pod becomes Ready and the alert stops firing for labs/pelican-proxy-staging.
