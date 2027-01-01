# Tasks: pgx-v5-11-upgrade

- [ ] 1. Complete go-toolchain-security-bump — DoD: Go >= 1.25 in use.
- [ ] 2. Bump pgx to v5.11.0 (depends on 1) — DoD: build green.
- [ ] 3. Add DSN parse test with the prod format (depends on 2) — DoD: test passes.
- [ ] 4. Deploy to admins, watch DB errors (depends on 3) — DoD: no new errors for 24h.

## Tests
- [ ] T1. Repository tests against a Postgres container.
- [ ] T2. Log check: bad password error shows redacted DSN.

## Rollback
Revert go.mod and image tag.
