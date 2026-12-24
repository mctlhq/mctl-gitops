# Tasks: playwright-1-66-0-evaluation

- [ ] 1. Bump `@playwright/test` and browsers to 1.66.0 — DoD: lockfile updated, CI installs it.
- [ ] 2. Run e2e and triage failures (depends on 1) — DoD: failures mapped to breaking changes.
- [ ] 3. Fix tests/snapshots (depends on 2) — DoD: suite green on 3 consecutive runs.

## Tests
- [ ] T1. Full e2e suite green.
- [ ] T2. Image build excludes Playwright.

## Rollback
Revert the bump commit to 1.65.2.
