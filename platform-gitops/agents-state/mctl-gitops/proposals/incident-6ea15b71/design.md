# Design: incident-6ea15b71

## Confidence: LOW

## Diagnosis
The workload itself is healthy: the single pod is Running and ready with zero restarts and serves traffic normally. ArgoCD reports the app as Synced but Degraded, and its health message attributes the degradation to the child resource external-secrets.io/ExternalSecret labs/labs-mctl-alice-dialogs. The most likely cause is that this ExternalSecret is not Ready (for example, the Vault path it references under teams/labs/mctl-alice/ is missing or has a missing property, or the secret store reference is wrong). The mctl-agent skill argocd_sync_failed did not recognize this signature. The exact ExternalSecret status condition was not observable with the available tools, hence low confidence.

## Proposed Fix
1. In platform-gitops/services/labs/mctl-alice/values.yaml (and any chart template that renders the ExternalSecret named labs-mctl-alice-dialogs), inspect the ExternalSecret's remoteRef key and properties and the secretStoreRef.
2. Verify the referenced Vault key/properties exist and match the naming convention teams/{team}/{app}/... ; correct the key or property in the values file if it is mistyped or stale.
3. If the dialogs secret is no longer used by the service, remove the ExternalSecret from values.
Do not change anything beyond the one ExternalSecret definition. Verify before applying, since the root cause is unconfirmed.

## Scope
Minimal. Only touch the single field or rule that causes this specific alert.
