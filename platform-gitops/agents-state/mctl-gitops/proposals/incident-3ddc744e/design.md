# Design: incident-3ddc744e

## Confidence: LOW

## Diagnosis
The agent-worker pods in labs/agent-worker-managed-preview (image main-990f2cf) start, call the agent API at http://labs-mctl-telegram-preview-base-service:8080/api/agent/v1 and receive "401: invalid credentials". The worker treats this as non-recoverable and exits 1, so the pods crashloop and ArgoCD reports Degraded. This is not a resource, image or probe problem. The most likely cause is that the worker token configured for this service does not match what the mctl-telegram preview instance accepts (rotated, never registered, or the preview's database was reset). Which side is stale cannot be determined from the logs. Note that two ReplicaSet versions (ca919fc and 990f2cf) both fail the same way, so a recent image change is not the cause.

## Proposed Fix
1. In platform-gitops/services/labs/agent-worker-managed-preview/values.yaml, inspect how the worker credential is wired (secret env var / ExternalSecret key reference). Confirm the key name and Vault path referenced are correct and exist. Fix only a wrong reference name if one is found.
2. If the reference is correct, no gitops change fixes this. The credential value itself (Vault, secret/teams/labs/agent-worker-managed-preview) or the worker registration on labs-mctl-telegram-preview must be re-issued by a human operator. Record that in the PR description instead of changing unrelated values.
3. Do not scale the deployment, change probes, or alter resources: the failure is authentication, not capacity.

## Scope
Minimal. Only the credential reference for this one service. Never write secret values into git.
