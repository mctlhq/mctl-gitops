# Requirements: incident-96774098

## Incident
- ID: argo-mctl-agents-investigate-72aaf2a1-1796774098
- Tenant: admins
- Service: mctl-agents
- Alert: workflow_failed
- Created: 2026-12-08T23:54:58.972304Z

### Summary
```
investigate https://github.com/mctlhq/.github/issues/474 Failed after 133.613520s — https://workflows.mctl.ai/workflows/argo-workflows/mctl-agents-investigate-72aaf2a1
```

## Evidence
### Labels
```
(none provided)
```

### Log Snippet
```
SDK reported api_error_status=429 (rate/usage limit exhausted): "You've hit your session limit · resets 1:10am (UTC)"
RateLimitEvent status=rejected rate_limit_type=five_hour overage_status=rejected overage_disabled_reason=out_of_credits
investigator exited 1
nothing to hand off
Primary investigate failed and no fallback token (claude-code-oauth-token-2) is set - cannot fall back.
primary attempt: Failed   fallback attempt: Failed
Neither the primary attempt nor the account-2 fallback succeeded - no durable result produced.
```

## Acceptance Criteria
- WHEN the change is applied THEN the alert stops firing for this tenant/service.
