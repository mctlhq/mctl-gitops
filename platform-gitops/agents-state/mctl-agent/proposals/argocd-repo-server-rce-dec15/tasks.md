# Tasks: argocd-repo-server-rce-dec15

- [ ] 1. Confirm deployed Argo CD version — DoD: version recorded.
- [ ] 2. Upgrade to 3.6.7/3.5.13/3.4.19 (depends on 1) — DoD: all Applications Healthy/Synced.
- [ ] 3. Run ArgoCDDrift skill tests against upgraded CRDs (depends on 2) — DoD: tests green.

## Tests
- [ ] T1. Table-driven ArgoCDDrift test with upgraded Application spec.

## Rollback
Revert Argo CD image tag in gitops; sync.
