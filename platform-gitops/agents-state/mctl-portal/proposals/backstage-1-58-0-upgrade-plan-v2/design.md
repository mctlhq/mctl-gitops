# Design: backstage-1-58-0-upgrade-plan-v2

## Current state
Backstage monorepo (yarn workspaces, Node 22||24), deployed via nginx/Docker -> mctl-gitops -> ArgoCD to tenant `admins` (see context/architecture.md). Extends `backstage-1-58-0-upgrade-plan`.

## Proposed solution
Staged rollout with gates:
1. Pre-flight: grep app-config for static OAuth client `backstage` and `awsalb`; check community-plugins release compatibility; audit custom plugins (observability) for direct Winston use.
2. Run `yarn backstage-cli versions:bump --release 1.58.0`; fix compile/build errors (Rspack 2, tar 8, i18next 26).
3. RBAC: confirm the permission policy grants location create+delete together for groups that edit locations.
4. Deploy to `admins`, smoke test (Dex login, scaffolder, TechDocs, k8s viewer, observability), then `labs` with memory watch.

## Alternatives
- Skip to a later release: leaves known hardening gaps open longer.
- Cherry-pick individual patched packages: more drift and harder maintenance.

## Platform impact
- Migrations: possible OAuth client rename; RBAC tweak for location update.
- Backward compatibility: breaking changes listed above; mitigated by pre-flight gates.
- Resource impact: Rspack affects build time only; runtime memory must not exceed baseline in `labs` (risky if it does; halt rollout).
- Risks: community-plugins lag, custom plugin Winston coupling; mitigated by compatibility check and revert path.
