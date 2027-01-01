# Design: go-toolchain-security-bump

## Current state
Go 1.24, chi 5.2.1, client-go 0.32 (see context/architecture.md). No govulncheck in CI.

## Proposed solution
Bump `go` directive and builder image to Go 1.26.12 (supported line; 1.27.5 acceptable), run `go get golang.org/x/net@latest && go mod tidy`, rebuild, run tests, add a govulncheck CI step.

## Alternatives
- Stay on 1.24 and patch x/net only: leaves stdlib CVEs unfixed.
- Jump to 1.27.5: newer, but more behavior change; 1.26.12 receives five of six fixes and the sixth is checked via govulncheck.

## Platform impact
- Migrations: none. Backward compatibility: no API change.
- Resource impact: negligible; no memory increase expected for `labs`.
- Risks: client-go 0.32 compatibility with new Go (mitigate: run full test suite, staged rollout in admins first).
