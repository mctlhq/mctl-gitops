# Design: incident-67da1963

## Diagnosis
The single pod of labs/pelican-proxy (image ghcr.io/mctlhq/pelican-proxy:0.37.0) is Running but not Ready: the readiness probe returns 503. The service's own logs show its in-app refresher failing every 60s because the upstream login/token endpoint answers with an HTML HTTP 500 page (refresh_token grant, silent renew, and full login all fail). This was confirmed independently in the current logs (still failing at 23:11Z). The pod has 0 restarts, there is no OOM or image problem, and no config change is recorded. The root cause is most likely an upstream dependency outage or an invalid/rotated credential, neither of which is visible from gitops values. The earlier skill (llm_diagnosis) also returned LOW confidence, fixable=false.

The sibling service labs/pelican-proxy-staging shows the identical failure at the same time, which points to a shared upstream. Fixing the upstream resolves both incidents; see proposal incident-1bff3eb9.

## Proposed Fix
No gitops change is supported by the evidence. Do not edit values.yaml (resources, image tag, probes) for this incident. Verify only; if a concrete gitops-side cause is found (for example a wrong upstream URL env var that was changed), make that single-field change. Do not loosen or remove the readiness probe to silence the alert.

## Confidence: LOW

## Scope
Minimal. No file changes unless verification finds a specific misconfigured field in services/labs/pelican-proxy values.
