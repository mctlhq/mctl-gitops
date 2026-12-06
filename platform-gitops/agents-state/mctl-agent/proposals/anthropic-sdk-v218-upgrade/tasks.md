# Tasks: anthropic-sdk-v218-upgrade

- [ ] 1. Check go.mod for the SDK; bump and fix error handling — DoD: change prepared and reviewed.
- [ ] 2. Run full test suite and build (depends on 1) — DoD: CI green.
- [ ] 3. Open PR and deploy via ArgoCD (depends on 2) — DoD: /healthz and /readyz OK after rollout.

## Tests
- [ ] T1. Existing table-driven tests pass.
- [ ] T2. A simulated network failure in diagnose is classified correctly via errors.As.

## Rollback
Revert the PR and let ArgoCD redeploy the previous image.
