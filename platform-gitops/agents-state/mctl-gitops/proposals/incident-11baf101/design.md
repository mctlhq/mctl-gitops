# Design: incident-11baf101

## Confidence: LOW

## Diagnosis
Same root cause as proposal incident-5c891168 (incident 574d7063-b423-492b-b79f-89f55c891168).
The ArgoCD app labs-agent-worker-pa-preview is Degraded because its pods crash-loop with
"pa worker: pool credential refused" (exit code 1) against
http://labs-mctl-telegram-preview-base-service.labs.svc:8080. Root cause is a credential
mismatch between the worker and the preview API; not confirmed beyond the logs.

## Proposed Fix
Handled by incident-5c891168. Apply that proposal's steps: verify the credential secret
reference and API base URL in services/labs/agent-worker-pa-preview/values.yaml; do not embed
any credential value; if references are correct, the credential must be re-issued by the owner
in Vault and no gitops change is needed. Optionally set replicaCount: 0 until fixed.

## Scope
Minimal. Do not duplicate changes made for incident-5c891168.
