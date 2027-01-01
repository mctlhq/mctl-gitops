# Tasks: mcp-go-v1-upgrade

- [ ] 1. Read changelog 0.31 -> 1.10, list breaking changes — DoD: notes in PR.
- [ ] 2. Bump dependency and fix compile errors (depends on 1) — DoD: build green.
- [ ] 3. Validate all 24 tools in MCP Inspector (depends on 2) — DoD: checklist complete.
- [ ] 4. Test a >30s tool call and the Claude.ai connector in staging (depends on 3) — DoD: succeeds.
- [ ] 5. Roll out to admins, monitor memory and errors (depends on 4) — DoD: stable 24h.

## Tests
- [ ] T1. Unit tests for tool handlers.
- [ ] T2. Org-membership check on each write tool.

## Rollback
Revert go.mod and the image tag.
