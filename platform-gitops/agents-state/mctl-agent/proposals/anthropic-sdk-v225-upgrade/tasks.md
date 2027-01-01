# Tasks: anthropic-sdk-v225-upgrade

- [ ] 1. Grep for beta headers — DoD: list of retired headers in use (likely none).
- [ ] 2. Bump SDK / remove headers (depends on 1) — DoD: builds.
- [ ] 3. Add 403 error handling (depends 2) — DoD: fallback to builtin skills.

## Tests
- [ ] T1. Table-driven test for 403 handling.
- [ ] T2. Request builder test asserts no retired headers.

## Rollback
Revert go.mod to v2.21.
