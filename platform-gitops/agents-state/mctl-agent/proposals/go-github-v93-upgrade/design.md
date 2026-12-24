# Design: go-github-v93-upgrade

## Current state
go-github used for PR creation (context/architecture.md).

## Proposed solution
Bump module path to v93, fix renamed types at call sites, set AllowedOrigins only if GitHub Enterprise is used (not expected).

## Alternatives
- Stay on v86: misses origin hardening.
- Custom transport guard: duplicates upstream.

## Platform impact
- Compile-time migration only; no runtime memory change.
- Risk: missed call-site behaviour; mitigate with PR-creation tests.
