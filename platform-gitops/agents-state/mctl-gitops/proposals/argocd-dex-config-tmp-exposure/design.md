# Design: argocd-dex-config-tmp-exposure

## Current state
Argo CD is reconciled from this repo via App-of-Apps/ApplicationSet (see context/architecture.md, ADR 0001). Target is v3.6.7.

## Proposed solution
confirm the deployed version includes the fix and that no other UID can read the Dex config in the argocd-dex-server pod Implemented as read-only verification plus a small manifest or CI change in `platform-gitops/`. No new runtime components.

## Alternatives
- Rely only on the version bump: drops defense in depth and leaves misconfigurations unnoticed.
- Manual review each release: not repeatable.

## Platform impact
- Migrations: none.
- Backward compatibility: config changes are additive.
- Resource impact: none in `labs` or `admins`.
- Risks: a stricter check may flag existing manifests; mitigate by report-only mode first.
