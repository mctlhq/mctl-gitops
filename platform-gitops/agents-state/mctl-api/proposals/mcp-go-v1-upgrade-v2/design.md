# Design: mcp-go-v1-upgrade

## Current state
mcp-go 0.31, 24 tools, Streamable HTTP, OAuth PKCE (context/architecture.md, ADR 0001).

## Proposed solution
Upgrade in a dedicated PR, adapt to API changes across 0.31 -> 1.10 (handler/tool registration, options), re-run MCP Inspector over all tools, verify Claude.ai connector in staging.

## Alternatives
- Intermediate upgrade steps: safer but more rollouts; used only if the direct jump breaks.
- Stay on 0.31: keeps known concurrency and timeout limitations.

## Platform impact
- Migrations: none. Compatibility: possible Go API changes; MCP spec behavior must be verified.
- Resource impact: expected neutral for `labs`; check memory after rollout.
- Risks: connector regression (mitigate: staging, Inspector, rollback).
