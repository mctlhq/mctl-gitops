# Design: nodejs-december-2026-security-v2

## Current state
Docker/nginx image built from a Node 22/24 base; see context/architecture.md.

## Proposed solution
Pin the base image tag to >=22.24.0 / 24.24.0, add a CI step asserting `node --version` against a minimum, and verify in the running pod.

## Alternatives
- Floating tags: deployed version unclear.
- Move to Node 26: outside our LTS policy.

## Platform impact
- Migrations: none. Compatibility: patch release.
- Resource impact: none for `labs`.
- Risks: low; rollback to previous image.
