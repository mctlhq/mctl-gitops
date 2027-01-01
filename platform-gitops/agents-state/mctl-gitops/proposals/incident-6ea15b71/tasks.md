# Tasks: incident-6ea15b71

1. [ ] Locate the ExternalSecret labs-mctl-alice-dialogs definition in platform-gitops/services/labs/mctl-alice/ (values.yaml or chart templates).
2. [ ] Verify its secretStoreRef and remoteRef key/properties against the Vault path convention teams/labs/mctl-alice/...; fix the mistyped or stale reference, or remove the ExternalSecret if unused.
3. [ ] Verify the change is limited to that single ExternalSecret definition.
