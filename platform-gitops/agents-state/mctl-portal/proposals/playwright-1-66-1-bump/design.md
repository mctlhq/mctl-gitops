# Design: playwright-1-66-1-bump

## Current state
Playwright is a devDependency used for e2e (context/architecture.md).

## Proposed solution
Bump `@playwright/test` to 1.66.1 in the yarn workspace, refresh browsers, run the suite, fix affected tests. Supersedes playwright-1-66-0-evaluation.

## Alternatives
- Stay on 1.65.x: older browsers.
- Bump to 1.66.0: superseded by the patch.

## Platform impact
- No migrations; dev-only; no `labs` impact. Risk: flaky tests, mitigated by a CI run.
