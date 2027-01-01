# Design: argo-workflows-4-1-8-upgrade-prereqs

## Current state
See context/architecture.md: ArgoCD reconciles this repo via App-of-Apps/ApplicationSets (ADR 0001); Argo Workflows runs all builds and deploys.

## Proposed solution
Diff 4.1.7 to 4.1.8 CHANGELOG, confirm ServerSideApply=true in the ArgoCD Application syncOptions, verify existing RBAC for workflowtaskresults, then bump the pin. Complements existing argo-workflows CVE proposals; fixed-version confirmation for CVE-2026-54526 is recorded here.

## Alternatives
- Stay on the current version and rely only on NetworkPolicy mitigation: rejected, does not fix the root cause.
- Jump to a newer minor/major line: rejected, higher blast radius (Argo 3.7.10 lesson).

## Platform impact
- Migrations: none beyond version pin changes in git.
- Backward compatibility: patch-level; behaviours noted in the design are verified before rollout.
- Resource impact: negligible; no new workloads, so no added memory pressure in `labs`.
- Risks and mitigations: roll out to `admins` first, then `labs`; keep previous pin for rollback.
