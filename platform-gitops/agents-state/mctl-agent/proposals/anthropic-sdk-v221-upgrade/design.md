# Design: anthropic-sdk-v221-upgrade

## Current state
Anthropic SDK (vendored or direct HTTP) is used for diagnose per context/architecture.md; prior proposals cover earlier versions.

## Proposed solution
Confirm SDK usage; bump to v2.21.0; set an explicit idle timeout (default 5 min, configurable via env); map context.DeadlineExceeded from streams to the existing diagnosis failure path so the circuit breaker counts it normally; no threshold change.

## Alternatives
- Accept the default timeout silently: behaviour change undocumented.
- Disable the timeout (0): risks hung diagnoses.

## Platform impact
- Migrations: none; config env var is optional.
- Resource impact: none; may free goroutines on stuck streams (good for `labs`).
- Risks: SDK API changes between versions; mitigated by compile and unit tests.
