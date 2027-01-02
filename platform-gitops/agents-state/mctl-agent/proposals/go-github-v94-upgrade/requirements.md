# Requirements: go-github v94 upgrade

## Context
google/go-github v94.0.0 (23 Dec) has breaking renames plus fixes for URL path escaping, Link-header pagination and HTTP-date `Retry-After`. mctl-agent uses go-github for fix-PR creation in `mctlhq/mctl-gitops`.

## Acceptance criteria (EARS)
1. WHEN the module is built THE SYSTEM SHALL depend on `github.com/google/go-github/v94` and no other go-github major version.
2. WHEN a fix PR is requested THE SYSTEM SHALL create the branch, commit and PR with behaviour identical to the pre-upgrade flow.
3. WHEN GitHub returns a rate-limit response with an HTTP-date `Retry-After` THE SYSTEM SHALL wait until that time before retrying.
4. WHEN paginated listings return repeated Link headers THE SYSTEM SHALL return each item exactly once.
5. WHEN the code uses a removed symbol (`BasicAuthTransport`, `UnauthenticatedRateLimitedTransport`, `WithHTTPClient`) THE SYSTEM SHALL use the GitHub App installation-token transport instead.
6. WHEN the upgrade is deployed THE SYSTEM SHALL NOT increase steady-state memory usage beyond 5% (tenant `labs` is near its memory limit).
7. WHEN the release is published THE SYSTEM SHALL have passing table-driven tests for all GitHub-facing code.
