# Roll Argo CD to v3.6.7 for the 15 Dec repo-server RCEs

## Context
On 15 Dec 2026 two CVSS 9.9 RCE flaws in the Argo CD repo-server were disclosed with public PoC. Fixes ship in 3.6.7 (also 3.5.13, 3.4.19). v3.6.7 supersedes the pending argocd-v3-6-6-helm-schema-patch proposal.

## User stories
- AS a platform operator I WANT to run Argo CD v3.6.7 SO THAT the platform stays secure and GitOps reconciliation keeps working.

## Acceptance criteria (EARS)
- WHEN v3.6.7 is available THE SYSTEM SHALL deploy it to Argo CD in `admins` and then `labs` via a git commit.
- WHILE the upgrade is pending THE SYSTEM SHALL restrict repo-server gRPC ingress to Argo CD components via NetworkPolicy.
- IF any chart's values.schema.json uses an external `$ref` THEN THE SYSTEM SHALL fix it before the rollout (Helm 4.3.3 rejects it).
- WHEN the rollout completes THE SYSTEM SHALL show all Applications Synced/Healthy.

## Out of scope
- Major version upgrades of Argo CD or Argo Workflows.
- Changes to the App-of-Apps/ApplicationSet pattern (ADR 0001).
