# Tasks: mcp-per-session-rate-limit

- [ ] 1. Complete mcp-go-1-9-upgrade — DoD: v1.9.0 deployed.
- [ ] 2. Enable limiter with env-configured read/write budgets (depends on 1) — DoD: limits apply per session.
- [ ] 3. Add `mcp_tool_ratelimited_total` metric (depends on 2) — DoD: visible at /metrics.
- [ ] 4. Tune defaults from a week of metrics (depends 3) — DoD: no false positives observed.

## Tests
- [ ] T1. Burst over limit gets a rate-limit error.
- [ ] T2. Two sessions are limited independently.
- [ ] T3. Limiter state freed after session close.

## Rollback
Set limits to unlimited via env var, or revert the config.
