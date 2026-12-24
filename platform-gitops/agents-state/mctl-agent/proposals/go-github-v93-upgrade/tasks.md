# Tasks: go-github-v93-upgrade

- [ ] 1. Bump module path to v93 — DoD: go mod tidy clean.
- [ ] 2. Fix renamed types (depends 1) — DoD: go build passes.
- [ ] 3. Verify auth with rotated installation token (depends 2) — DoD: staging PR created.

## Tests
- [ ] T1. Table-driven tests for PR creation path.

## Rollback
Revert to previous go-github version.
