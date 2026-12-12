# Go 1.27.5 release bump with golang.org/x/net v0.64.0

## Context
Go 1.27.5 and 1.26.12 shipped on 8 Dec 2026 fixing six stdlib CVEs (CVE-2026-97044, -97047, -97048, -97049, -97050, -97053). GO-2026-7051/7052 additionally require golang.org/x/net v0.64.0. This supersedes the pre-release proposal go-1275-security-release-bump.

## User stories
- AS a platform operator I WANT the toolchain and x/net patched SO THAT the webhook/MCP-facing service is not exposed to known stdlib flaws.

## Acceptance criteria (EARS)
- WHEN the change is merged THE SYSTEM SHALL build with Go 1.27.5 (go.mod toolchain and Dockerfile) and pass all tests.
- WHEN dependencies are resolved THE SYSTEM SHALL use golang.org/x/net >= v0.64.0.
- WHEN govulncheck runs THE SYSTEM SHALL report no reachable findings from the listed advisories.
- IF health checks or tests regress THEN THE SYSTEM SHALL be rolled back to the previous image.

## Out of scope
- Go minor version upgrades; CI gate changes.
