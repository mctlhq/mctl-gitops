# Tasks: nodejs-december-2026-security-v2

- [ ] 1. Pin base image to patched Node — DoD: Dockerfile updated.
- [ ] 2. (depends on 1) Add CI version assertion — DoD: CI fails on older Node.
- [ ] 3. (depends on 1) Deploy and check pod version — DoD: `node --version` shows patched release.

## Tests
- [ ] T1. CI fails when given an old base image.

## Rollback
Revert to previous image tag via ArgoCD.
