# Tasks: go-github v94 upgrade

1. **Inventory usage** — grep go-github call sites and removed symbols. DoD: list in PR description. Deps: none.
2. **Bump dependency** — update `go.mod`/imports to v94, `go mod tidy`. DoD: builds. Deps: 1.
3. **Fix breaking renames** — adapt request types/method names. DoD: `go vet` clean. Deps: 2.
4. **Tests** — table-driven tests with httptest fake for PR creation, pagination, Retry-After HTTP-date. DoD: `go test ./...` passes, covers criteria 2-4. Deps: 3.
5. **Vuln and memory check** — run `govulncheck`; compare memory in staging. DoD: no new findings, memory within +5%. Deps: 4.
6. **Release and monitor** — deploy to `admins`, verify one fix PR end to end. DoD: PR created successfully. Deps: 5.
7. **Track upstream health** — add a reminder to the researcher sources. DoD: noted in next inbox. Deps: none.
