# Tasks: argo-workflows-4-1-8-upgrade-prereqs

- [ ] 1. Read CHANGELOG 4.1.7..4.1.8 — DoD: notes recorded, CVE-2026-54526 fix status confirmed.
- [ ] 2. Verify ServerSideApply and workflowtaskresults RBAC (depends on 1) — DoD: manifests in git.
- [ ] 3. Bump pin to v4.1.8 (depends on 2) — DoD: controller healthy.
- [ ] 4. Run canary workflow (depends on 3) — DoD: succeeds and is archived.

## Tests
- [ ] T1. Canary build workflow Succeeded.
- [ ] T2. Archive worker shows no NOT NULL constraint errors.

## Rollback
Revert the version-pin commit in this repo; ArgoCD/Argo Workflows reconcile back to the previous version.
