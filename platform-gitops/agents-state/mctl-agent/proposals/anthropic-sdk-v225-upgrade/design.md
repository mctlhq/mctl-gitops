# Design: anthropic-sdk-v225-upgrade

## Current state
Anthropic client used for diagnose (context/architecture.md); may be SDK or direct HTTP.

## Proposed solution
Bump to v2.25.0 (or audit headers if direct HTTP), strip retired headers, keep explicit stream idle timeout from the v2.21 work, add 403 handling.

## Alternatives
- Stay on v2.21: leaves retired headers risk.
- Direct HTTP only: more maintenance.

## Platform impact
- No migration; backward compatible.
- Memory neutral; labs unaffected.
- Risk: behaviour change from HTTP/2; mitigate with canary.
