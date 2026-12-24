# Tasks: nodejs-december-2026-security

- [ ] 1. Bump Node base image tag to the patched version — DoD: Dockerfile pins >= 22.24.0 / 24.24.0.
- [ ] 2. Add CI version assertion (depends on 1) — DoD: CI fails on older Node.
- [ ] 3. Deploy to `admins` via GitOps (depends on 2) — DoD: pod reports patched `process.version`; login, catalog and observability pages load.

## Tests
- [ ] T1. Dex SSO login works.
- [ ] T2. Calls to mctl-api, Vault and Prometheus succeed over TLS.

## Rollback
Revert the image tag in mctl-gitops and let ArgoCD sync.
