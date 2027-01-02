# Guard against secret exposure from invalid last-applied-configuration (CVE-2026-159567)

## Context
Argo CD skips secret masking in diffs when the last-applied-configuration annotation is invalid JSON; fixed in 3.3.14/3.4.7/3.5.1/3.6.0. Tenant `labs` is memory-constrained; this proposal adds no workload to it.

## User stories
- AS a platform operator I WANT a CI lint that rejects manifests with a malformed last-applied-configuration annotation and a check that the fix is deployed SO THAT platform credentials and sync behavior stay safe.

## Acceptance criteria (EARS)
- WHEN the audit runs THE SYSTEM SHALL report the deployed Argo CD version and whether it contains the fix.
- WHEN a finding is detected THE SYSTEM SHALL record it with the affected path under `platform-gitops/`.
- IF the deployed version lacks the fix THEN THE SYSTEM SHALL schedule the bump to v3.6.7 or later through the existing upgrade proposals.
- WHILE the change is rolled out THE SYSTEM SHALL keep ApplicationSet-generated Applications syncing (ADR 0001).

## Out of scope
- Argo CD major upgrades, migration to Flux, and edits to `agents-state/`.
