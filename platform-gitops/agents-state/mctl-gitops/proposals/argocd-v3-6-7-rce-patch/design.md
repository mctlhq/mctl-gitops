# Design: argocd-v3-6-7-rce-patch

## Current state
See context/architecture.md: ArgoCD reconciles this repo via App-of-Apps/ApplicationSets (ADR 0001); Argo Workflows runs all builds and deploys.

## Proposed solution
Bump the Argo CD image/chart pin to v3.6.7 (patch on the 3.6 line, includes Helm 4.3.3 from v3.6.6). Before rollout, audit all charts used by ApplicationSet-generated apps for external $ref in values.schema.json. Apply a repo-server NetworkPolicy as interim mitigation (see argocd-repo-server-rce-network-isolation).

## Alternatives
- Stay on the current version and rely only on NetworkPolicy mitigation: rejected, does not fix the root cause.
- Jump to a newer minor/major line: rejected, higher blast radius (Argo 3.7.10 lesson).

## Platform impact
- Migrations: none beyond version pin changes in git.
- Backward compatibility: patch-level; behaviours noted in the design are verified before rollout.
- Resource impact: negligible; no new workloads, so no added memory pressure in `labs`.
- Risks and mitigations: roll out to `admins` first, then `labs`; keep previous pin for rollback.
