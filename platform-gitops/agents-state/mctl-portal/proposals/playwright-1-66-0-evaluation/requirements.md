# Evaluate Playwright 1.66.0 for e2e

## Context
Playwright 1.66.0 (10 Dec) adds retry rules, per-project web servers and `locateOnlyVisible`, with breaking changes to `waitForFunction`, cookie default path and aria snapshots. Playwright is a dev dependency for e2e.

## User stories
- AS a developer I WANT current Playwright SO THAT e2e stays supported and reliable.

## Acceptance criteria (EARS)
- WHEN the e2e suite runs on 1.66.0 THE SYSTEM SHALL pass with no new failures.
- IF a test fails due to a documented breaking change THEN THE SYSTEM SHALL have the test updated rather than pinned back.
- WHILE building the runtime image THE SYSTEM SHALL not include Playwright.

## Out of scope
- Adopting new features such as MP4 screencast.
