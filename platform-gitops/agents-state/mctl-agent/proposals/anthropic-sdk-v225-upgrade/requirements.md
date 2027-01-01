# Adopt anthropic-sdk-go v2.25.0

## Context
v2.25.0 (18 Dec) removes eight retired beta headers and adds MCP image results, HTTP/2 fix and new 403 errors. Supersedes anthropic-sdk-v221-upgrade.

## User stories
- AS an operator I WANT diagnose calls to stay valid SO THAT LLMDiagnosis keeps working.

## Acceptance criteria (EARS)
- WHEN the agent builds a Claude request THE SYSTEM SHALL NOT send any retired beta header.
- IF the API returns 403 organization_mcp_servers_disabled or organization_media_urls_disabled THEN THE SYSTEM SHALL log it and fall back to builtin skills.
- WHEN the SDK is bumped THE SYSTEM SHALL pass all existing diagnose tests.

## Out of scope
- New MCP features, Files API, Skills API.
