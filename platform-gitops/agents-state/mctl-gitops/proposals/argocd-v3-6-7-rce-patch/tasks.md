# Tasks: argocd-v3-6-7-rce-patch

- [ ] 1. Audit charts for external `$ref` in values.schema.json — DoD: list of affected charts, all fixed.
- [ ] 2. Apply interim repo-server NetworkPolicy (depends on none) — DoD: only Argo CD pods reach repo-server gRPC.
- [ ] 3. Bump pin to v3.6.7 in admins (depends on 1) — DoD: all apps Synced/Healthy.
- [ ] 4. Bump pin in labs (depends on 3) — DoD: same, labs memory unchanged.

## Tests
- [ ] T1. Render all Helm charts with Helm 4.3.3 — no schema errors.
- [ ] T2. Post-upgrade `argocd app list` shows no OutOfSync/Degraded regressions.

## Rollback
Revert the version-pin commit in this repo; ArgoCD/Argo Workflows reconcile back to the previous version.
