# Validate permissions and Dex OIDC against Backstage 1.57.x behavior changes

## Context
Backstage 1.57.4 requires catalog.location.delete in addition to catalog.location.create for location updates, and matches OIDC redirect URI / client ID patterns case-sensitively. These may break catalog-import and Dex SSO.
Note: related earlier proposals exist in this directory (e.g. rbac-location-update-permission, backstage-1-57-1-version-fix); reviewers should merge or supersede as appropriate.

## User stories
- AS a platform engineer I WANT pre-flight checks of RBAC policy and Dex redirect settings before the 1.57 upgrade SO THAT the portal stays secure and stable.

## Acceptance criteria (EARS)
- WHEN a user with location.create but not location.delete updates a location THE SYSTEM SHALL deny it, and the permission policy SHALL be updated for intended roles.
- WHEN a user logs in through Dex THE SYSTEM SHALL complete the OIDC flow with case-matching redirect URI and client ID.
- IF the redirect configuration differs in case from Dex's registration THEN THE SYSTEM SHALL be corrected before rollout.

## Out of scope
- Migrating off Backstage (ADR 0001); unrelated plugin upgrades.
