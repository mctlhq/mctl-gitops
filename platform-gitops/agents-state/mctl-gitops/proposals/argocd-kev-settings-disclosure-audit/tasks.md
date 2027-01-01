# Tasks: argocd-kev-settings-disclosure-audit

- [ ] 1. Record deployed versions and image tags from Helm values — DoD: versions listed in the PR description.
- [ ] 2. Map each CVE to its fixed release and mark covered/not covered (depends on 1) — DoD: table committed in the PR.
- [ ] 3. Apply config mitigations or fold into the pending patch rollout (depends on 2) — DoD: ArgoCD synced healthy in admins, then labs.

## Tests
- [ ] T1. Version endpoint shows the fixed release after sync.
- [ ] T2. Smoke test: representative build/deploy workflow succeeds.

## Rollback
Git revert the version bump commit; ArgoCD resyncs the previous version.
