# Patch Argo CD against 15 Dec repo-server RCEs

## Context
Two CVSS 9.9 flaws (GHSA-32j2-vqvw-hj3m, GHSA-43vj-mr2c-f2gw) allow shell command execution in the Argo CD repo-server pod. Fixed in 3.6.7, 3.5.13, 3.4.19. mctl-agent opens PRs in mctl-gitops, which this repo-server renders.

## User stories
- AS a platform operator I WANT Argo CD patched SO THAT crafted repo content cannot execute commands.

## Acceptance criteria (EARS)
- WHEN the platform Argo CD version is older than 3.6.7/3.5.13/3.4.19 THE SYSTEM SHALL be upgraded to the patched release of its minor line.
- WHILE the upgrade is pending THE SYSTEM SHALL require human review of all mctl-agent PRs touching repo URLs or SSH proxy settings.
- IF Argo CD exposes the new CRD changes THEN the agent ArgoCDDrift skill SHALL pass its table-driven tests.

## Out of scope
- Argo CD upgrade across minor lines; repo-server redesign.
