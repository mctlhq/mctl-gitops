# Validate Argo Workflows v4.1.8 bump prerequisites

## Context
Argo Workflows v4.1.8 (18 Dec) is the latest patch after 4.1.7. Release notes require server-side apply for CRDs, explicit RBAC for workflow pods on workflowtaskresults.argoproj.io, and token-based Argo Server login. Missing any would break central build and deploy pipelines.

## User stories
- AS a platform operator I WANT a verified, safe bump from 4.1.7 to 4.1.8 SO THAT the platform stays secure and GitOps reconciliation keeps working.

## Acceptance criteria (EARS)
- WHEN bumping to v4.1.8 THE SYSTEM SHALL apply CRDs with server-side apply.
- WHEN workflow pods run THE SYSTEM SHALL have a Role/RoleBinding permitting workflowtaskresults.argoproj.io create/patch.
- IF the Argo Server requires a login token THEN THE SYSTEM SHALL provide it via ExternalSecret from Vault.
- WHEN the bump completes THE SYSTEM SHALL successfully run a canary build workflow and archive it without errors.

## Out of scope
- Major version upgrades of Argo CD or Argo Workflows.
- Changes to the App-of-Apps/ApplicationSet pattern (ADR 0001).
