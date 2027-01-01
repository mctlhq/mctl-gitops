# Migrate to go-github v93

## Context
v93.0.0 has breaking Request-type renames, restricts credentials to configured API/upload origins and validates upload hosts. Supersedes go-github-v86-upgrade.

## User stories
- AS a security owner I WANT tokens sent only to GitHub origins SO THAT redirects cannot leak them.

## Acceptance criteria (EARS)
- WHEN the agent calls GitHub THE SYSTEM SHALL send credentials only to the configured origins.
- WHEN a PR is created THE SYSTEM SHALL behave identically to before the upgrade.
- IF a call site uses a renamed option type THEN THE SYSTEM SHALL compile against the new Request types.

## Out of scope
- Using new APIs (SBOM, stargazers).
