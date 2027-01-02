# Tasks: argocd-invalid-last-applied-annotation-guard

- [ ] 1. Record deployed Argo CD version and relevant config — DoD: values listed in the PR description.
- [ ] 2. Implement the check or hardening described in design.md (depends on 1) — DoD: change merged in report-only mode.
- [ ] 3. Enforce and document the result (depends on 2) — DoD: findings resolved and a note added to the inbox.

## Tests
- [ ] T1. Run the check against current `services/*/*` — DoD: no unexpected failures.
- [ ] T2. Run the check against a deliberately bad sample — DoD: it is flagged.

## Rollback
Revert the commit; ArgoCD reconciles back to the previous state.
