# Adopt anthropic-sdk-go v2.27.0

## Context
v2.27.0 (22 Dec) makes beta `stop_details` a union type and adds `schema_enforcement_failed` plus a resumption beta. Diagnose phase calls Claude; code that reads refusal fields must check the union type first. Supersedes `anthropic-sdk-v225-upgrade`.

## User stories
- AS a platform operator I WANT the SDK current SO THAT diagnose calls do not break on API/type changes.

## Acceptance criteria (EARS)
- WHEN the module is built THE SYSTEM SHALL compile against anthropic-sdk-go v2.27.0.
- WHEN a response carries `stop_details` THE SYSTEM SHALL check its union type before reading refusal fields.
- IF the stop type is `schema_enforcement_failed` THEN THE SYSTEM SHALL fall through to the next ranked skill and log it.
- WHILE the circuit breaker is active THE SYSTEM SHALL keep thresholds unchanged.

## Out of scope
- Enabling the resumption beta (separate proposal); circuit breaker tuning.
