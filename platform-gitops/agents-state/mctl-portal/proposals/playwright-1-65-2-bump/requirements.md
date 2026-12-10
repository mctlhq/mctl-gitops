# Bump Playwright to 1.65.2 for e2e

## Context
Playwright v1.65.2 (1 Dec) updates dependencies to address security advisories. Playwright is a dev/e2e-only dependency.
Note: related earlier proposals exist in this directory (e.g. playwright-1-65-1-bump, playwright-1-65-1-upgrade); reviewers should merge or supersede as appropriate.

## User stories
- AS a platform engineer I WANT @playwright/test pinned at 1.65.2 and browsers reinstalled SO THAT the portal stays secure and stable.

## Acceptance criteria (EARS)
- WHEN CI installs dependencies THE SYSTEM SHALL resolve @playwright/test 1.65.2.
- WHEN e2e runs THE SYSTEM SHALL pass with the new browser builds.
- WHILE the production image is built THE SYSTEM SHALL not include Playwright.

## Out of scope
- Migrating off Backstage (ADR 0001); unrelated plugin upgrades.
