# Design: anthropic-sdk-v227-upgrade

## Current state
LLMDiagnosis uses the Anthropic API for diagnose (context/architecture.md). Prior upgrade proposals up to v225 exist.

## Proposed solution
Bump the module to v2.27.0, fix compile errors, add a helper that switches on the `stop_details` union type, and handle `schema_enforcement_failed` as a skill failure. If the code uses direct HTTP, only audit for retired beta headers and stop-reason parsing.

## Alternatives
- Stay on v225: leaves union-type mismatch risk later.
- Enable resumption now: adds behavior change with no prod data; deferred.

## Platform impact
- Migrations: none. Backward compatible with existing tickets.
- Resource impact: negligible; no extra memory in `labs`.
- Risks: compile breaks in refusal handling; mitigated by table-driven tests.
