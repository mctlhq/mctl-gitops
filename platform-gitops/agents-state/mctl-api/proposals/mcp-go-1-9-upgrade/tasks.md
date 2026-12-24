# Tasks: mcp-go-1-9-upgrade

- [ ] 1. Snapshot current tools/list JSON — DoD: file committed as a test fixture.
- [ ] 2. Bump mcp-go to v1.9.0 and fix compile errors (depends on 1) — DoD: builds, tests pass.
- [ ] 3. Make write-tool handlers respect ctx cancellation (depends on 2) — DoD: reviewed for all 13 write tools.
- [ ] 4. Validate in MCP Inspector and Claude.ai connector (depends on 2) — DoD: all 24 tools pass.
- [ ] 5. Deploy to `admins` (depends on 3, 4) — DoD: healthy, no goroutine growth after 24h.

## Tests
- [ ] T1. tools/list matches snapshot.
- [ ] T2. Null-ID request returns JSON-RPC error.
- [ ] T3. Client disconnect cancels a running tool handler.

## Rollback
Revert go.mod and image tag to mcp-go 0.31 build.
