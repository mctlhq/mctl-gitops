# Bump Playwright to 1.66.1

## Context
Playwright 1.66.1 (18 Dec) is a patch on 1.66.0, with browser rolls and a WebKit locale fix. 1.66.0 behavior changes (async `waitForFunction`, cookie default path, aria snapshot `[required]`) may affect e2e.

## User stories
- AS a developer I WANT current Playwright SO THAT e2e runs on current browsers.

## Acceptance criteria (EARS)
- WHEN Playwright is bumped THE SYSTEM SHALL pass the full e2e suite in CI.
- IF an e2e test depends on a changed 1.66 behavior THEN THE SYSTEM SHALL have it updated.
- WHILE the change is dev-only THE SYSTEM SHALL NOT alter the production image or `labs` memory.

## Out of scope
- Test rewrites unrelated to the bump.
