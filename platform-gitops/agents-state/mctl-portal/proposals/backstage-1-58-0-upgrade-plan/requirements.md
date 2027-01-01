# Plan upgrade to Backstage 1.58.0

## Context
Backstage 1.58.0 (15 Dec) ships security hardening (URL reader traversal checks, scaffolder `.git` rejection, TechDocs symlink rejection, stricter location update permissions) and breaking changes (reserved `backstage` static OAuth client ID, Rspack 2 frontend build, Winston removal, `awsalb` signer).

## User stories
- AS a platform admin I WANT the portal on 1.58.0 SO THAT the hardening fixes are active.
- AS a developer I WANT the upgrade verified SO THAT login, scaffolder and TechDocs keep working.

## Acceptance criteria (EARS)
- WHEN the upgrade starts THE SYSTEM SHALL have waited at least one week after the 1.58.0 release and confirmed community-plugins compatibility.
- IF a static auth client uses ID `backstage` THEN THE SYSTEM SHALL rename it before deploy so the auth backend starts.
- WHEN the new build is deployed THE SYSTEM SHALL pass catalog, scaffolder, TechDocs, kubernetes and observability smoke tests.
- WHEN a location is updated THE SYSTEM SHALL require both create and delete permissions, and the RBAC mapping SHALL grant them to intended groups.
- WHILE running in `labs` THE SYSTEM SHALL NOT exceed its current memory usage.

## Out of scope
- Backstage migration to other portals; major version jumps beyond 1.58.
