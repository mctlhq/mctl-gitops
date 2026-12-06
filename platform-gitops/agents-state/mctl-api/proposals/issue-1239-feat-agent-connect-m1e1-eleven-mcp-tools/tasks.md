# Tasks: issue-1239-feat-agent-connect-m1e1-eleven-mcp-tools

Parent: mctl-gitops `e3571ca5`, proposal `issue-1230-feat-agent-connect-m1-native-mcp-onboard`, task 6 (design
sections 4 and 6 "Tool to REST loopback"). Files owned: `internal/mcp/collab.go`, `internal/mcp/collab_test.go`,
`internal/mcp/connect.go`, `internal/mcp/export_test.go`, `internal/mcp/connect_isolation_test.go`. Not touched:
`internal/mcp/server.go`, `TestNewMCPServer_ToolCount`, `docs/portal-allowlist.json`, `docs/collaboration.md`,
`internal/auth`, `internal/collab`, `internal/api` (including `connect_host.go`), `cmd/api`, `helm/`. Commits carry
an `Agent:` trailer.

- [ ] 1. Connect loopback helper `connectCall(ctx, method, path, body)` in `internal/mcp/connect.go`: caller token
  from `auth.TokenFromContext` only, error on empty token before any request, no `apiToken` fallback, JSON body,
  `req.Host = auth.ConnectHost`, fixed `s.apiURL`, Connect-only client with redirects disabled, non-2xx mapped to
  `<code>: <message>`; `connectRequest` keeps its signature and delegates; `ConnectCall` exported in
  `export_test.go`. — DoD: compiles; existing `TestConnectRegistryIsolationAndLoopback` still passes its loopback
  part.
- [ ] 2. Route table `collabToolRoutes` and the eleven tool builders in `internal/mcp/collab.go` (6 read, 3 request,
  2 de-escalate) with argument validation (id shapes, RFC 3339 `expires_at`, non-empty `idempotency_key`,
  `url.PathEscape`), leave taking the member from `auth.UserFromContext(ctx).PrincipalID()`, no `owner_*` fields,
  REST body returned unchanged, `decide_url` prefix check against `auth.ConnectBaseURL + "/collab/"`, annotations
  and descriptions saying request tools cannot decide. (depends on 1) — DoD: `go vet` and `golangci-lint` clean.
- [ ] 3. Register `s.collabTools()` in `NewConnectMCPServer` (not via `connectExtraTools`), keeping
  `connectAudienceMiddleware` outermost. (depends on 2) — DoD: production Connect registry lists exactly the eleven
  names; main registry and `TestNewMCPServer_ToolCount` unchanged.
- [ ] 4. Test harness in `internal/mcp` tests: real merged `api.NewRouter` with Connect ready, Connect MCP handler,
  fake `api.CollabStore` and `PrincipalMembership`, principal-mode OAuth server, forged Connect-audience tokens with
  principals, request recorder (method, path, Host, body). (depends on 3) — DoD: harness used by tasks 5-7.
- [ ] 5. Update `connect_isolation_test.go`: replace the "production Connect registry lists 0 tools" assertion with
  the exact eleven-name set; keep all other assertions. (depends on 3) — DoD: test passes.
- [ ] 6. Write the tests listed below in `internal/mcp/collab_test.go`. (depends on 4) — DoD: `go test -p 1 -race
  ./internal/mcp/...` passes; whole suite `go test -p 1 ./...` passes.
- [ ] 7. Per-slice mutation run: apply each mutation listed in T9 by hand, run the tests, revert; record mutation ->
  failing test in the PR description (the docs entry is M1e2's). (depends on 6) — DoD: every mutation kills at
  least one test; table in the PR body.

## Tests

- [ ] T1. (parent T14) `TestConnectRegistryExactToolSet`: `NewServer("", "").NewConnectMCPServer().ListTools()`
  equals exactly the eleven names; `NewMCPServer().ListTools()` contains none of them and no name containing
  `collab`; the Connect registry contains no main tool name.
- [ ] T2. (parent T14) `TestCollabToolsRoundTrip`: through the real router over HTTP, each of the eleven tools
  succeeds with a Connect-audience token; the recorder sees exactly one loopback request per call with
  `Host: connect.mctl.ai` on the fixed loopback address, and the fake store sees the expected method call with the
  caller's principal; results are the REST bodies unchanged.
- [ ] T3. (parent T14/T11) `TestCollabToolsAudienceAndHost`: a default-audience token is refused at the Connect HTTP
  gate and, when the registry is called directly with that user, by `connectAudienceMiddleware`, with zero store
  calls; a Connect token on the main host never reaches a collab tool.
- [ ] T4. (parent T10, tool level) `TestCollabToolsNeverReachDecideOrConfirmRoutes`: walk `collabToolRoutes` and all
  recorded requests from T2; no path under `/collab/`, none containing `confirm`, `accept` or `decline`, no
  `PATCH`; recorded set equals the table; no tool name contains `confirm`, `accept`, `approve`, `activate` or
  `decline`.
- [ ] T5. `TestConnectCallHelperProperties` (one subtest per property): JSON body with `Content-Type`; error text
  `<code>: <message>`; a 302 is not followed (redirect target sees zero hits) and is an error; only the context
  token is sent although the server has `apiToken = "SERVICE"`; empty context token errors with zero requests.
- [ ] T6. `TestCollabToolArgumentValidation`: missing, non-string or ill-shaped ids, ids containing `/` or `..`,
  bad `expires_at`, empty `idempotency_key`, empty `operation` each return a tool error with zero REST calls;
  `expires_at` and `idempotency_key` reach the fake store unchanged; no REST body or query contains
  `owner_principal` or `owner_tenant`.
- [ ] T7. `TestLeaveUsesCallersOwnPrincipal`: leave sends `DELETE .../members/<caller prn>` even when an extra
  `member`/`principal` argument is supplied; a caller with no principal is refused without a REST call.
- [ ] T8. `TestCollabDecideURLOnlyFromRESTWithConnectPrefix`: the REST `decide_url` is returned unchanged; a backend
  returning `https://evil.example/collab/...`, `https://connect.mctl.ai/other` or no `decide_url` on a request
  tool gives a tool error and the URL does not appear in the result.
- [ ] T9. (parent T13, slice part) mutation run recorded in the PR: remove `CheckRedirect`; restore the `apiToken`
  fallback; drop the empty-token check; drop the `decide_url` prefix check; drop id validation or
  `url.PathEscape`; register one collab tool in the main registry; drop `connectAudienceMiddleware` from the
  Connect registry; send `Content-Type` without JSON encoding. Each makes at least one of T1-T8 or T10 fail.
- [ ] T10. `TestConnectDarkInvariant`: with `ConnectRoutes{Ready: false}` every Connect-host `/mcp` tools/list and
  tools/call answers 503 `connect_unavailable`; with `Ready: true`, the MCP handler mounted and no `Collab` nor
  `CollabStore`, each of the eleven tools returns `IsError` and the test fails if any reports success.
- [ ] T11. Regression: `TestNewMCPServer_ToolCount` and the portal allowlist test pass unchanged; `go vet`,
  `golangci-lint`, `go test -p 1 ./...` green.

## Rollback

Revert the merge commit. The change is code-only in `internal/mcp` (one new file, three edited files): no schema,
env var, helm value, flag or deployed configuration changes, and production Connect stays dark through
`cmd/api/connect.go` `const ready = false` before and after. Reverting returns the Connect registry to empty and
`connectRequest` to its M1b behaviour; nothing else needs restoring.
