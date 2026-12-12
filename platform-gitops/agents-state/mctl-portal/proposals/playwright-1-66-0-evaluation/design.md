# Design: playwright-1-66-0-evaluation

## Current state
Playwright e2e per `context/architecture.md`; previously on 1.65.x.

## Proposed solution
Bump `@playwright/test` to 1.66.0 on a branch, run the suite, fix tests affected by `waitForFunction`, cookie path or aria snapshot changes (`[required]`), refresh snapshots, then merge.

## Alternatives
- Stay on 1.65.2: delays inevitable work.
- Adopt new features now: scope creep.

## Platform impact
- Dev/CI only; no runtime or `labs` memory impact.
- Risk: flaky tests; mitigate by running the suite repeatedly before merge.
