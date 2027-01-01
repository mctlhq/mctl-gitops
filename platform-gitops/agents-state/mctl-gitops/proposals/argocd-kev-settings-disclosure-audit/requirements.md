# Audit exposure to actively exploited Argo CD issues

## Context
CVE-2024-37152 (unauthenticated settings disclosure) entered CISA KEV on 16 Dec; CVE-2026-159580 affects the ApplicationSet controller on v2.8-2.10 only. Source: inbox/2026-12-26.md.

## User stories
- AS a platform operator I WANT these advisories verified against our deployed versions SO THAT no exploitable component remains in the GitOps control plane.

## Acceptance criteria (EARS)
- WHEN auditing THE SYSTEM SHALL confirm no Argo CD or ApplicationSet controller image older than 2.11.3 is pinned.
- IF /api/v1/settings on ops.mctl.ai returns data without authentication THEN THE SYSTEM SHALL be fixed or restricted at the ingress.
- WHEN the audit completes THE SYSTEM SHALL record the result in the PR.

## Out of scope
- Major version upgrades of Argo CD or Argo Workflows.
- Changes to other services or to `context/`.
