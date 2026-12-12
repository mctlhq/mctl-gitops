# Adopt anthropic-sdk-go v2.21.0 with explicit stream idle timeout

## Context
v2.21.0 (10 Dec) adds a 5-minute stream idle timeout (error wrapping context.DeadlineExceeded), preserves API error status when a connection drops mid-body, and stops sending first-party credentials to other platforms. The diagnose phase calls the Anthropic API. This supersedes the v2.18 proposal. If the service uses direct HTTP instead of the SDK, this is a no-op.

## User stories
- AS an operator I WANT predictable diagnose-call timeouts and retries SO THAT stuck streams do not stall ticket processing.

## Acceptance criteria (EARS)
- WHEN the diagnose client opens a stream THE SYSTEM SHALL set option.WithStreamIdleTimeout explicitly.
- WHEN a stream idles beyond the limit THE SYSTEM SHALL treat the error as retryable/fallback and mark the skill attempt failed without crashing.
- WHEN the API returns an error status THE SYSTEM SHALL handle *anthropic.Error with the original status.
- IF the SDK is not used THEN THE SYSTEM SHALL require no change.

## Out of scope
- Prompt or model changes; circuit breaker threshold changes.
