# Design: playwright-1-65-2-bump

## Current state
Backstage portal per context/architecture.md (yarn workspaces, Node 22/24, Dex SSO, Postgres). Exact installed Backstage version must be read from yarn.lock / backstage.json at implementation time.

## Proposed solution
Bump @playwright/test (and playwright-core) to 1.65.2 in the e2e workspace and refresh the CI browser cache.

## Alternatives
- Do nothing / defer: rejected, leaves known exposure or risk.
- Cherry-pick individual package bumps: viable only if a full bump is blocked by plugin compatibility.

## Platform impact
- Migrations: none expected.
- Backward compatibility: follow release notes of the target version.
- Resource impact: neutral; no added memory in `labs` (not risky).
- Risks: regression in custom plugins (observability); mitigated by e2e and staged rollout in `admins`.
