# Design: argocd-v3-6-7-secondary-hardening

## Current state
See context/architecture.md: ArgoCD reconciles this repo via App-of-Apps/ApplicationSets (ADR 0001); Argo Workflows runs all builds and deploys.

## Proposed solution
Grep this repo for the listed settings and review repo-server/extension logs after rollout. Executed as a pre-check of argocd-v3-6-7-rce-patch.

## Alternatives
- Stay on the current version and rely only on NetworkPolicy mitigation: rejected, does not fix the root cause.
- Jump to a newer minor/major line: rejected, higher blast radius (Argo 3.7.10 lesson).

## Platform impact
- Migrations: none beyond version pin changes in git.
- Backward compatibility: patch-level; behaviours noted in the design are verified before rollout.
- Resource impact: negligible; no new workloads, so no added memory pressure in `labs`.
- Risks and mitigations: roll out to `admins` first, then `labs`; keep previous pin for rollback.
