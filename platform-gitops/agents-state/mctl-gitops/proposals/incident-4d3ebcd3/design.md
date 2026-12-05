# Design: incident-4d3ebcd3

## Confidence: LOW

## Diagnosis
mctl-agent escalated this with a LOW-confidence, fixable=false diagnosis. Independent review of the labs/mctl-telegram logs shows the service is healthy: the pod is serving many successful MCP tool calls, the ChatGPT connector client is admitted (cimd client admitted, mapped=true), and authorization_code and refresh_token grants succeed. The only error seen is a WARN no_session for user 546115 (get_my_identity reports connected=false), meaning that user completed OAuth but has not linked a Telegram session, so tool calls fail. This is a per-user state or client-side connector problem, not a resource limit, crash or bad deploy, and not a values.yaml or alert-rule setting. No gitops change is supported by the evidence. The alert may be a small-sample ratio (at least half of few chatgpt grants), and may clear on its own.

## Proposed Fix
No resource, image or ingress change is justified. Implementer should verify only, and make a change only if the check below shows a concrete misconfiguration:
1. Inspect the MctlTelegramConnectorNoFirstCall rule in the monitoring rules in mctl-gitops. Confirm the threshold has a minimum-sample guard (for example, requires at least N grants in 6h) so that one or two users who never link a Telegram session do not trip it. If no guard exists, add one (field: the expr of that rule; add a minimum grant-count condition).
2. If the rule already has a guard, make no change and close the proposal as not needed.
Any fix to connector behaviour (for example the no_session path) belongs in the mctl-telegram code repo and is out of scope here.

## Scope
Minimal. Only the single alert rule above, and only if it lacks a sample-size guard.
