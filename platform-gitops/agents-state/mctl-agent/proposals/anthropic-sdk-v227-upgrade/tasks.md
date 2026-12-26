# Tasks: anthropic-sdk-v227-upgrade

- [ ] 1. Bump go.mod to v2.27.0 and fix compile errors — DoD: `go build ./...` passes.
- [ ] 2. Add union-aware `stop_details` helper (depends on 1) — DoD: refusal fields only read after type check.
- [ ] 3. Handle `schema_enforcement_failed` as skill failure (depends on 2) — DoD: next skill tried, event logged.

## Tests
- [ ] T1. Table-driven tests for each `stop_details` variant.
- [ ] T2. Existing LLMDiagnosis tests pass.

## Rollback
Revert go.mod/go.sum and the helper commit; redeploy previous image.
