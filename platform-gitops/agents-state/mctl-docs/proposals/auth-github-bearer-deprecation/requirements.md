# Raw GitHub tokens refused for platform admins (GITHUB_BEARER_MODE)

version-status: unverified, see commit SHA (dc8f2ca, c37fe96; mctl-api release 4.189.0 tagged 2026-12-14, no gitops bump observed)

## Context
mctl-api commits dc8f2ca and c37fe96 (2026-12-12) changed how a raw GitHub personal access token (PAT) is handled when sent as the bearer credential. For platform admins it is now refused by default. The behaviour is controlled by `GITHUB_BEARER_MODE` with values `deny-admin` (default), `deny` and `observe`. For other callers the PAT still works but is deprecated and will stop being accepted (mctlhq/mctl-api#525).

`docs/security/authentication.md` may still describe a GitHub PAT as a normal bearer. This is a breaking behavioural change, so readers may follow instructions that no longer work. The page body was not re-read by the analyst; the spec-writer also had no access to page bodies or the source repos, so facts below come only from the inbox README highlight.

## User stories
- AS a platform admin I WANT to know that a raw GitHub PAT is refused SO THAT I switch to a supported login path instead of debugging 401/403 errors.
- AS a developer using a PAT as bearer I WANT to know it is deprecated SO THAT I migrate before it stops working.
- AS a platform operator I WANT the `GITHUB_BEARER_MODE` values documented SO THAT I can pick the right rollout mode.

## Acceptance criteria (EARS)
- WHEN a reader opens docs/security/authentication.md THE SYSTEM SHALL state that raw GitHub tokens as bearer are refused for platform admins by default.
- WHEN a reader looks for supported authentication paths THE SYSTEM SHALL name `mctl auth login` and OAuth via mctl.ai/mcp.
- WHEN a reader looks at non-admin callers THE SYSTEM SHALL state that PAT bearer still works but is deprecated (mctl-api#525) and will stop being accepted.
- IF a reader is an operator THEN THE SYSTEM SHALL list `GITHUB_BEARER_MODE` values `deny-admin` (default), `deny`, `observe`, with meanings marked `<TODO: confirm with author of dc8f2ca>` where not derivable from the README line.
- WHILE the deprecation is in effect THE SYSTEM SHALL mark PAT-as-bearer instructions in docs/mcp/connecting.md as deprecated.
- WHILE prod version is unverified THE SYSTEM SHALL not claim a specific release as the one shipping the change without confirmation.

## Out of scope
- Migration guide for legacy integrations.
- The date PAT support is removed (not stated in sources).
- The dialogs-status service principal and OAuth scope fix.
