# Design: incident-bef6531c

## Confidence: LOW

## Diagnosis
Duplicate of incident 2a33a9b0-8299-4b01-9cf7-f2bb6ea15b71 (proposal incident-6ea15b71): the same ArgoCD app labs-mctl-alice is Degraded because of the ExternalSecret labs/labs-mctl-alice-dialogs, while the pod is healthy and the app is Synced. Exact ExternalSecret failure condition was not observable.

## Proposed Fix
Same as proposal incident-6ea15b71: inspect the ExternalSecret labs-mctl-alice-dialogs definition for service labs/mctl-alice in platform-gitops/services/labs/mctl-alice/values.yaml (remoteRef key/property, secretStoreRef), correct a mistyped or missing Vault reference, or remove the ExternalSecret if unused. If that proposal already produced a PR, make no further change.

## Scope
Minimal. Only touch the single field or rule that causes this specific alert.
