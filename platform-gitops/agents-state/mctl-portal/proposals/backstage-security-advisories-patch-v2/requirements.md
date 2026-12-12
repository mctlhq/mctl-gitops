# Verify and close the Backstage October advisory batch

## Context
Advisories published 2026-10-07 affect scaffolder-backend (task log/event credential exposure), techdocs-node (MkDocs sanitizer bypass, local publisher file exposure), proxy-backend (base path escape), backend-defaults (symlink traversal, reader boundaries), search-backend and kubernetes-backend. Earlier proposals exist, but the deployed versions are not recorded in `context/`.

## User stories
- AS a platform operator I WANT proof that all affected packages are patched SO THAT secrets and hosts are not exposed.

## Acceptance criteria (EARS)
- WHEN dependencies are resolved THE SYSTEM SHALL contain @backstage/plugin-scaffolder-backend >= 4.1.0, plugin-techdocs-node >= 1.15.4, plugin-proxy-backend >= 0.6.19, plugin-search-backend >= 2.1.6 and backend-defaults >= 0.17.8.
- WHEN CI runs THE SYSTEM SHALL fail if any listed package resolves below its minimum.
- IF the kubernetes-backend advisory CVE-2026-106561 is unfixed in the resolved version THEN THE SYSTEM SHALL upgrade it to the patched release.
- WHILE running in `labs` THE SYSTEM SHALL not increase memory usage.

## Out of scope
- Backstage major upgrade; techdocs-zensical migration.
