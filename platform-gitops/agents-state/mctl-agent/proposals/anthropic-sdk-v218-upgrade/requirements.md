# Evaluate and bump anthropic-sdk-go to v2.18.0

## Context
v2.18.0 (3 Dec) redacts URL credentials in errors, improves stream error handling, and wraps network errors so direct *url.Error type assertions no longer match.

## User stories
- AS a platform operator I WANT the diagnose client on a current SDK SO THAT the service stays secure and stable.

## Acceptance criteria (EARS)
- WHEN the change is merged THE SYSTEM SHALL build and pass all existing tests.
- WHEN an Anthropic API call fails with a network error THE SYSTEM SHALL behave as described in design.md.
- IF the change causes a test or health-check regression THEN THE SYSTEM SHALL be rolled back to the previous image.
- WHILE running in tenant `admins` THE SYSTEM SHALL not increase memory usage noticeably (`labs` is memory constrained and is not affected).

## Out of scope
- Changes to circuit breaker thresholds, SQLite, or skill architecture.
