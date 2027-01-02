# Design: go-github v94 upgrade

## Decision
Bump to `go-github/v94` in a single PR, touching only the GitHub client wrapper package (no new abstractions). Stay with the library; the maintainer's "last release" remark is tracked as a risk, not a reason to switch now.

## Changes
- `go.mod`/imports: `v93` (or current) -> `v94`.
- Adapt renamed request types (`...Request`, passed by value) and renamed methods (e.g. `Repositories.Edit` -> `Update`) at the call sites used for branch, commit, PR and file-content operations.
- Remove any use of removed transports/options; authentication stays on the App installation token (rotated every 30 min by `cwft-rotate-github-token`).
- No data schema or API endpoint changes; REST/MCP endpoints of mctl-agent are unaffected.

## Risks
- Compile-time breakage only in the GitHub wrapper; mitigated by tests against an httptest GitHub fake.
- Upstream sustainability: add a note to watch the repo; re-evaluate a fork/alternative if no release in 6 months.
- Memory: library-only change, expected neutral for `labs`.
