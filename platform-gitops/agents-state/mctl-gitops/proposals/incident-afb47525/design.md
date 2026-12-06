# Design: incident-afb47525

## Confidence: LOW

## Diagnosis
The ArgoCD app is Degraded only because its Deployment never becomes healthy. The service logs show the root cause: the agent-worker authenticates to http://labs-mctl-telegram-preview-base-service:8080/api/agent/v1 and gets "401: invalid credentials". The worker treats this as non-recoverable, exits with code 1, and the pod crash-loops (BackOff). This is a credential mismatch between the worker and the labs mctl-telegram preview API, not a manifest or sync defect. The skill (argocd_sync_failed) found no signature because the Degraded state is a symptom. Related incidents (same cause): 8fad6a37-4c10-47d2-9b5d-6d5b0bd8d38d, ca494f2b-86eb-404e-8e2e-1886b20f9abc, 36706b37-ddef-4006-b86d-6ecf3ddc744e, 015996dc-9523-4345-882a-5170b4d29ca9.

## Proposed Fix
Secrets must not be altered by this proposal. In platform-gitops/services/labs/agent-worker-managed-preview/values.yaml:
1. Identify which secret/env var supplies the worker credential and the target preview API token. Confirm that the referenced secret key exists and is the one the labs mctl-telegram preview service accepts. If the reference is wrong (wrong key or secret name), correct the reference only.
2. If the credential is simply stale in Vault (not representable in gitops), make no values change and record in the PR description that an operator must rotate or re-sync the Vault secret.
3. If the preview worker is not meant to run now, set replicaCount to 0 for this preview service so it stops alerting.

## Scope
Minimal. Only the credential reference or replica count of labs/agent-worker-managed-preview. Do not touch other services or secret values.
