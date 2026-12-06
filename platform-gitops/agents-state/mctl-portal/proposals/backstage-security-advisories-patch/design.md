# Design: backstage-security-advisories-patch

## Current state
Backstage portal per context/architecture.md (yarn workspaces, Node 22/24, Dex SSO, Postgres). Exact installed Backstage version must be read from yarn.lock / backstage.json at implementation time.

## Proposed solution
Bump Backstage to the latest 1.57.x via `yarn backstage-cli versions:bump`, which is past the one-week compatibility wait of ADR 0001. Verify via yarn why that the fixed versions resolve. Confirm whether the local TechDocs publisher and Elasticsearch search are in use.

## Alternatives
- Do nothing / defer: rejected, leaves known exposure or risk.
- Cherry-pick individual package bumps: viable only if a full bump is blocked by plugin compatibility.

## Platform impact
- Migrations: none expected.
- Backward compatibility: follow release notes of the target version.
- Resource impact: neutral; no added memory in `labs` (not risky).
- Risks: regression in custom plugins (observability); mitigated by e2e and staged rollout in `admins`.
