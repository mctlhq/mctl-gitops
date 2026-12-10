# Requirements: incident-67da1963

## Incident
- ID: 38cee4d3-b542-4d52-97f1-213567da1963
- Tenant: labs
- Service: pelican-proxy
- Alert: KubeDeploymentReplicasMismatch (type: generic, source: alertmanager)
- Created: 2026-12-09T22:24:45.350835Z

### Summary
```
Deployment has not matched the expected number of replicas.
```

## Evidence
### Labels
```
tenant: labs
service: pelican-proxy
severity: warning
source: alertmanager
```

### Log Snippet
```
[refresher] refresh_token grant failed: non-JSON token response: <!DOCTYPE html>
[refresher] silent renew failed: silent renew did not reach callback (500)
[refresher] performing full login
[refresher] refresh failed: unexpected 500 fetching login form
(sequence repeats every 60s, still occurring at 2026-12-09T23:11:16Z)
```

## Acceptance Criteria
- WHEN the upstream login/token endpoint is healthy and credentials are valid THEN the pod becomes Ready and the alert stops firing for labs/pelican-proxy.
