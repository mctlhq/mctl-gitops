# Design: mcp-go-v1-upgrade-v3

## Current state
See context/architecture.md: mark3labs/mcp-go 0.31, 24 tools, Streamable HTTP (ADR 0001 keeps mcp-go).

## Proposed solution
Upgrade mcp-go to 1.10 in one PR, adapt API changes, validate each tool with MCP Inspector and an integration test, roll out staged.

## Alternatives
- Stay on current version: rejected, leaves known issues open.
- Partial/backport patches: rejected, higher maintenance cost.

## Platform impact
- Migrations: none.
- Backward compatibility: Tool schemas and endpoint /mcp must stay unchanged; check auth middleware hooks.
- Resource impact: neutral; no expected memory increase in `labs` (flag as risky only if RSS grows in canary).
- Risks and mitigations: staged rollout via ArgoCD with quick revert.
