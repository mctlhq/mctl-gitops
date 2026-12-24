# Roll Argo CD to v3.6.6 and audit Helm schema refs

## Context
Argo CD v3.6.6 (10 Dec) bundles Helm 4.3.3 fixing GHSA-93vf-7wpc-3qjq and supersedes the v3.6.4 proposal. Helm now rejects external $ref in values.schema.json, which can break rendering.

## User stories
- AS a platform operator I WANT a patched Argo CD without broken chart renders SO THAT the GitOps control plane stays secure and reconciling.

## Acceptance criteria (EARS)
- WHEN the change is rolled out THE SYSTEM SHALL reach Healthy/Synced for all ApplicationSet-generated apps in `admins` and `labs`.
- WHILE the rollout is in progress THE SYSTEM SHALL keep existing Applications reconciling without manual intervention.
- IF post-rollout verification fails THEN THE SYSTEM SHALL be rolled back via git revert.
- WHEN the fixed version is running THE SYSTEM SHALL no longer exhibit the vulnerable behavior described.

## Out of scope
- Major version upgrades, migrating away from ArgoCD, new components.
