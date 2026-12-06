# Design: incident-24511edc

## Confidence: LOW

## Diagnosis
The managed pool worker is not scaled down and not misscraped: it is crash-looping. On every start it polls
http://labs-mctl-telegram-preview-base-service:8080/api/agent/v1 and gets `401: invalid credentials`, which the worker
treats as non-recoverable and exits 1. The credential in use is AGENT_API_TOKEN, the aud=agent-pool token delivered by
ExternalSecret labs-agent-worker-managed-preview-api from Vault path
secret/data/platform/labs/agent-worker-managed-preview/api (property `token`). So that token is most likely revoked,
expired, or no longer matches what mctl-telegram-preview accepts (for example the pool token jti was revoked as part of
the documented rollback, or the preview API signing key rotated). This is inferred from the logs; the Vault value and the
server-side reason for the 401 were not observed. Nothing in the committed values.yaml (resources, image, env) explains a
401. The prior mctl-agent diagnosis also found no deploy or config change.

## Proposed Fix
No git-only change is known to fix this. The credential lives in Vault and must be re-minted out of band
(POST /api/agent/pool-token with pool_name agent-worker-managed-preview, then write it to the Vault path above); the
ExternalSecret refreshes hourly, then the pods need a restart. The implementer must not invent or commit any token.

Git-side options, only after verifying the cause:
- If the pool was intentionally rolled back, set `replicaCount: 0` in
  platform-gitops/services/labs/agent-worker-managed-preview/values.yaml (current: 1) to stop the crash loop, and note
  that the alert will keep firing while managed accounts exist.
- Otherwise leave values.yaml unchanged and record in the PR description that remediation is a Vault token rotation
  by a human operator.

## Scope
Minimal. Only platform-gitops/services/labs/agent-worker-managed-preview/values.yaml `replicaCount`, and only if the
rollback case is confirmed. Do not touch the other env or ExternalSecret entries.
