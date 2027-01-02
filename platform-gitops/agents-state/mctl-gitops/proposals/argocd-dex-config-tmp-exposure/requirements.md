# Verify and harden Dex config secret handling (CVE-2026-159575)

## Context
Argo CD writes the Dex config, including client and connector secrets, to /tmp/dex.yaml with world-readable permissions in versions before 3.4.15/3.5.9/3.6.3. Tenant `labs` is memory-constrained; this proposal adds no workload to it.

## User stories
- AS a platform operator I WANT confirm the deployed version includes the fix and that no other UID can read the Dex config in the argocd-dex-server pod SO THAT platform credentials and sync behavior stay safe.

## Acceptance criteria (EARS)
- WHEN the audit runs THE SYSTEM SHALL report the deployed Argo CD version and whether it contains the fix.
- WHEN a finding is detected THE SYSTEM SHALL record it with the affected path under `platform-gitops/`.
- IF the deployed version lacks the fix THEN THE SYSTEM SHALL schedule the bump to v3.6.7 or later through the existing upgrade proposals.
- WHILE the change is rolled out THE SYSTEM SHALL keep ApplicationSet-generated Applications syncing (ADR 0001).

## Out of scope
- Argo CD major upgrades, migration to Flux, and edits to `agents-state/`.
