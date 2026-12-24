# Tasks: anthropic-sdk-v221-upgrade

- [ ] 1. Verify SDK usage and current version — DoD: documented in PR; stop if unused.
- [ ] 2. (depends on 1) Bump to v2.21.0 — DoD: build passes.
- [ ] 3. (depends on 2) Set stream idle timeout explicitly and handle DeadlineExceeded — DoD: table-driven tests pass.

## Tests
- [ ] T1. Simulated idle stream returns a handled error.
- [ ] T2. API error status preserved in *anthropic.Error handling.

## Rollback
Revert to the prior SDK version.
