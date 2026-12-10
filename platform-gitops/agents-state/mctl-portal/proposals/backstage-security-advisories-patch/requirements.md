# Patch Backstage CVE batch (scaffolder, kubernetes, proxy, techdocs, search)

## Context
Backstage advisories published 2026-10-07 (CVE-2026-106501/02/04/06 scaffolder, 106561 kubernetes, 106491 proxy, 106508 techdocs, 106562 search, 106494 backend-defaults) expose task secrets, masked k8s values and enable proxy path escape for authenticated users. Fixed in Backstage >= 1.54.6; latest is 1.57.4.
Note: related earlier proposals exist in this directory (e.g. backstage-security-advisories-bump, scaffolder-task-events-ordering-cves, techdocs-path-traversal-fix); reviewers should merge or supersede as appropriate.

## User stories
- AS a platform engineer I WANT all affected @backstage packages upgraded to fixed versions (scaffolder-backend >= 4.1.0, proxy-backend >= 0.6.17, search-backend >= 2.1.6, backend-defaults >= 0.17.8) SO THAT the portal stays secure and stable.

## Acceptance criteria (EARS)
- WHEN the portal is built THE SYSTEM SHALL resolve every affected @backstage package at or above its fixed version.
- WHEN a user reads another user's scaffolder task THE SYSTEM SHALL not return internal execution data or secrets.
- IF the search engine is Elasticsearch/OpenSearch THEN THE SYSTEM SHALL run search-backend >= 2.1.6.
- WHILE the local TechDocs publisher is used THE SYSTEM SHALL not serve files outside the docs tree.

## Out of scope
- Migrating off Backstage (ADR 0001); unrelated plugin upgrades.
