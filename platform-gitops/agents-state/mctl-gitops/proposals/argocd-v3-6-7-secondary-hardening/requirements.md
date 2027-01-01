# Verify secondary hardening fixes in Argo CD v3.6.7

## Context
v3.6.7 also changes behaviour: client Argo CD headers are no longer forwarded to extension backends, implicit bare repos are refused, Helm post-renderer is refused in the Kustomize Helm wrapper, and ARGOCD_GPG_ENABLED=false now skips integrity checks consistently. Our configs may rely on old behaviour.

## User stories
- AS a platform operator I WANT confirmation that no config depends on the old behaviour SO THAT the platform stays secure and GitOps reconciliation keeps working.

## Acceptance criteria (EARS)
- WHEN preparing the v3.6.7 rollout THE SYSTEM SHALL have been checked for use of ARGOCD_GPG_ENABLED=false, Argo CD extensions, kustomize helm post-renderers and bare repo URLs.
- IF any dependency on old behaviour is found THEN THE SYSTEM SHALL document and migrate it before the bump.
- WHEN the rollout completes THE SYSTEM SHALL show no new repo-server or extension errors.

## Out of scope
- Major version upgrades of Argo CD or Argo Workflows.
- Changes to the App-of-Apps/ApplicationSet pattern (ADR 0001).
