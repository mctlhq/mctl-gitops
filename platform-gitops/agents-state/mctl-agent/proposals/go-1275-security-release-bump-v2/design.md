# Design: go-1275-security-release-bump-v2

## Current state
Go 1.24 per context/architecture.md; earlier proposals (go-1275-security-release-bump, go-1274-nethttp-maxbytes-patch) cover the bump pre-release.

## Proposed solution
Update the `go`/`toolchain` directive and Dockerfile base image to the 1.27.5 patch line in the repo's current minor series (confirm 1.26.12 if the service is still on 1.26), run `go get golang.org/x/net@v0.64.0 && go mod tidy`, run govulncheck, build and test. Single small PR.

## Alternatives
- Wait for the next scheduled bump: leaves known CVEs open.
- Jump minor version: larger risk, separate proposal.

## Platform impact
- Migrations: none. Backward compatible (patch release).
- Resource impact: none for `labs` (build-time only).
- Risks: image rebuild regressions; mitigated by tests and image rollback.
