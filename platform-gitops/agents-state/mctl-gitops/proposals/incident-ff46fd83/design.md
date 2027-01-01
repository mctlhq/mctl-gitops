# Design: incident-ff46fd83

## Confidence: LOW

## Diagnosis
mctl-agent diagnosed CPU throttling on labs/libertex-predictions (analysis: CPU limit needs to be increased) but escalated because CPUThrottlingHigh is on the human-review-only list. Logs show the service periodically aggregating 120 markets from 5 sources, computing consensus, and serving a ~146 KB /api/markets response, which is a bursty CPU workload that plausibly hits a low CPU limit. Health endpoints return 200, so this is a performance warning, not an outage. Logs also show a recurring unrelated application error (MCP list_markets rejects a too-large `limit` argument, falling back to another path); this is a possible code issue and may add CPU cost, but it is not part of this fix. Actual current CPU requests/limits and throttling ratio were not observable with the available tools, so the new value must be verified.

## Proposed Fix
In platform-gitops/services/labs/libertex-predictions/values.yaml, locate `resources.limits.cpu` and raise it modestly (for example double the current value, or to 500m if currently lower). Keep `resources.requests.cpu` unchanged unless it exceeds the new limit. If the limit is already generous, do not change it; instead leave a note in the PR that throttling originates from burst load and needs a code-level investigation.

## Scope
Minimal. Only touch the single CPU limit field for this service. Do not change other fields. Separately (out of scope here), the MCP `list_markets` limit validation error could be filed as an issue against the service repository.
