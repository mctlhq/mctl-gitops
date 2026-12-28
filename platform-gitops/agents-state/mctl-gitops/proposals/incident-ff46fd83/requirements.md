# Requirements: incident-ff46fd83

## Incident
- ID: e80a6cd3-b816-478b-bbd5-0004ff46fd83
- Tenant: labs
- Service: libertex-predictions
- Alert: CPUThrottlingHigh (type resource_limit)
- Created: 2026-12-28T08:53:44.977718Z

### Summary
```
Processes experience elevated CPU throttling.
```

## Evidence
### Labels
```
source: alertmanager
severity: warning
tenant: labs
service: libertex-predictions
```

### Log Snippet
```
collected markets=120 sources_ok=5/5
consensus rows=116 multi=0
mcp tool list_markets error: Input validation error: Invalid arguments for tool list_markets: limit: Too big:
mcp fallback: mcp tool error
[warn] an upstream response is buffered to a temporary file /tmp/proxy_temp/0000000042 while reading upstream, request: "GET /api/markets HTTP/1.1"
GET /api/markets 200 146348 (response body about 146 KB, repeated every ~1 minute)
GET /api/quotes 200 1386
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
