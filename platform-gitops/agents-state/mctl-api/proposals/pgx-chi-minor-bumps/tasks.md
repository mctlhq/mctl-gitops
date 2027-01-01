# Tasks: pgx-chi-minor-bumps

- [ ] 1. Confirm Go toolchain >= 1.25 (depends on go-toolchain-security-bump) — DoD: build uses it.
- [ ] 2. Bump pgx to 5.11 and chi to 5.5 — DoD: build and tests green.
- [ ] 3. Audit DSN and middleware usage (depends 2) — DoD: findings in PR.
- [ ] 4. Check GO-2026-6823/6824 against new versions with govulncheck (depends 2) — DoD: no findings.
- [ ] 5. Deploy via ArgoCD (depends 3, 4) — DoD: healthy pods, DB queries OK.

## Tests
- [ ] T1. Integration tests against Postgres.
- [ ] T2. DSN parse test.
- [ ] T3. Rate-limit and client-IP middleware tests.

## Rollback
Revert go.mod and image tag.
