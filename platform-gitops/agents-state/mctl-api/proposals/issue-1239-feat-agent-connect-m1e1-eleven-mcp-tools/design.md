# Design: issue-1239-feat-agent-connect-m1e1-eleven-mcp-tools

Parent specification: mctl-gitops `e3571ca5`, proposal `issue-1230-feat-agent-connect-m1-native-mcp-onboard`
(digest `sha256:055d1195...948fb`). This slice implements parent task 6, design section 4 (tool list, request-only
and de-escalation classes, tool/scope matrix) and the "Tool to REST loopback" bullet of design section 6. Tests owned
here: T14 in full, the tool-level part of T10, and per-slice T13 mutations for the predicates this slice owns.

## Current state

Read at mctl-api `b639ab5` (merge of #1246, M1c).

- `internal/mcp/connect.go` (M1b): `NewConnectMCPServer()` builds the `mctl-connect` registry with three
  middlewares in order `connectAudienceMiddleware` (refuses any caller whose `auth.User` is not
  `IsConnectAudience()`, error `collab_audience_refused`), `tracingMiddleware`, `recoverToolPanic`. It registers
  only `s.connectExtraTools()` (a test hook, nil in production), so the production registry is empty.
  `NewConnectStreamableHTTPHandler()` serves it stateless. `connectRequest(ctx, method, path)` builds a request to
  `s.apiURL+path` with `req.Host = auth.ConnectHost` and sends it through `s.doRequest(req, s.effectiveToken(ctx))`:
  no body, the shared `s.httpClient` (follows redirects by default), and `effectiveToken` falls back to
  `s.apiToken` when the context has no token.
- `internal/mcp/server.go`: `Server` holds `apiURL` (loopback in-process: `NewInProcessServer` uses
  `http://localhost:<port>`), `apiToken`, `httpClient` (30 s timeout, `tracingTransport`) and the
  `connectExtraTools` hook. `doRequest` keeps only `error` for most refusals (it keeps `code` only for
  `decide_page_required`), so the collaboration codes (`collab_*`) would be lost through it.
- `internal/mcp/export_test.go`: exports `SetConnectExtraTools` and `ConnectRequest` to `mcp_test`.
- `internal/mcp/connect_isolation_test.go` (`TestConnectRegistryIsolationAndLoopback`, M1b T14 part): real loopback
  round trip through `api.NewRouter` with a stub tool and a stub collab handler; asserts audience refusal both at
  the HTTP gate and inside the registry; currently asserts the production Connect registry lists 0 tools. That
  assertion must change to the exact eleven-name set.
- `internal/mcp/workitems.go` / `workitems_test.go`: the house style for thin REST-wrapping tools
  (`mcplib.NewTool` with title/read-only/destructive annotations, `requiredIDArg`, a per-family call helper) and the
  recorded-request "never reaches route X" test (`TestWorkItemHandoffToolsNeverReachExecutionRoutes`, #868 T9) that
  parent T10 asks to copy.
- `internal/api/handlers_collab.go` (M1c): `collabRoutes(store)` mounts 14 routes under `/api/v1/collab` with a
  per-user limit (`collabPerUserLimit = 120`/min). Relevant bodies: `createProject` {tenant, title};
  `requestInvitation` {recipient_principal, expires_at RFC 3339, idempotency_key} and returns `decide_url =
  auth.ConnectBaseURL + "/collab/invitations/" + id`; `requestGrant` {grantee_principal, operation, expires_at,
  idempotency_key} returns `decide_url = auth.ConnectBaseURL + "/collab/grants/" + id`; `removeMember` DELETE
  `/projects/{id}/members/{prn}` lets a member remove itself; `revokeGrant` DELETE `/grants/{id}`; `access` GET
  `/projects/{id}/access?operation=`; `identity` GET `/identity`. Both request handlers also accept forged
  `owner_principal` / `owner_tenant` fields and refuse them; tools must never send them. Errors are
  `writeErrorCode` bodies `{"error": msg, "code": code}` (`internal/api/handlers_read.go`).
- `internal/api/router.go`: `NewRouter` mounts `collabRoutes(opts.CollabStore)` into `Connect.Collab` when
  `Connect != nil && Connect.Collab == nil && CollabStore != nil`. `api.CollabStore` (`interfaces.go`) is exported,
  so an `mcp_test` fake can implement it. `internal/api/handlers_collab_test.go` has a `fakeCollab` and a
  `collabHarness` (OAuthServer with `ConnectReady`, `PrincipalMode`, `TenantAuthzPrincipal`, a
  `PrincipalMembership` fake), but they are in package `api` and not importable; M1e1 writes its own equivalents.
- `internal/api/connect_host.go`: `connectRouter` exempts loopback peers from the per-IP limit
  (`skipLoopbackRateLimit`, the #1237 rate-limit contract), runs `connectBearerRequired`, the auth middleware and
  `connectHostAudienceGate`, then serves `/mcp` and `/api/v1/collab/*`; with `Collab == nil` it answers 404
  `not_found`; with `Ready == false` the whole Connect host answers 503 `connect_unavailable`.
- `internal/auth/connect.go`: `ConnectHost = "connect.mctl.ai"`, `ConnectBaseURL = "https://connect.mctl.ai"`.
  `auth.TokenFromContext` (`oidc.go`), `(*User).PrincipalID()` (`principal.go`).
- `internal/collab/ids.go`: id shapes `cprj_`, `cinv_`, `cgr_`, `prn_` + 26 Crockford base32, unexported.
- `cmd/api/connect.go`: `configureConnect` with `const ready = false`, mounts `MCP` but never `Collab`.
- `docs/collaboration.md` exists (M1b sections "Connect contract audit", "Connect endpoint in this slice",
  "Audience mutation run"); owned append-only by M1e2, untouched here.

Deployed state checked:
- `mctl_get_service_config(team=admins, service=mctl-api)`: error "service not found: admins/mctl-api". The
  deployed mctl-api config was not observed through this tool.
- `$MCTL_GITOPS_ROOT/services/*/`: no `mctl-api` directory under `admins`, `karabu`, `labs`, `namax66`, `redloop`;
  the platform's own mctl-api deployment is not in the mounted paths. Not observed, not assumed absent.
- Repo `helm/values.yaml`: no `COLLAB_*` key yet (expected; M1e2 adds them).
- Consequence: this slice changes no deployed configuration and no flag, so the gap is recorded under Open
  questions and does not block.

## Proposed solution

### 1. Connect loopback helper (`internal/mcp/connect.go`)

Add `connectCall(ctx, method, path string, body any) ([]byte, error)`:

- Token: `tok := auth.TokenFromContext(ctx)`; if empty, return `errConnectNoToken`
  (`collab_token_missing: no caller token`) before building any request. Never calls `effectiveToken`, never reads
  `s.apiToken`.
- Target: `s.apiURL + path`, `req.Host = auth.ConnectHost`. `path` is always assembled by the tool from constants
  and escaped, validated ids, never from request headers.
- Body: when `body != nil`, `json.Marshal` it and set `Content-Type: application/json`; `Accept:
  application/json`; `Authorization: Bearer <tok>`.
- Client: a Connect-only `*http.Client` held on the `Server` (`connectClient`, built lazily or in `NewServer`) that
  reuses `s.httpClient.Transport` and `Timeout` and sets `CheckRedirect` to return `http.ErrUseLastResponse`.
- Result: 2xx returns the body bytes unchanged. Any other status (including 3xx) returns an error
  `<code>: <message>` from `{"code","error"}`; if the body is not such JSON, `http_<status>: <first 200 bytes>`.
  Transport errors are wrapped without the loopback URL (`request failed`), as `server.go` already strips `apiURL`
  from messages.
- `connectRequest(ctx, method, path)` keeps its signature and becomes `return s.connectCall(ctx, method, path,
  nil)`; `ConnectRequest` in `export_test.go` keeps working. Add `ConnectCall` to `export_test.go` for the helper
  property tests.

### 2. The eleven tools (`internal/mcp/collab.go`, new)

A fixed route table is the single source of what the tools can reach:

```go
type collabRoute struct {
    tool   string
    method string
    path   string // template with {id} / {prn}
    class  string // "read", "request", "deescalate"
}
var collabToolRoutes = []collabRoute{
    {"mctl_list_collab_projects",      GET,    "/api/v1/collab/projects", "read"},
    {"mctl_get_collab_project",        GET,    "/api/v1/collab/projects/{id}", "read"},
    {"mctl_list_collab_invitations",   GET,    "/api/v1/collab/invitations", "read"},
    {"mctl_list_collab_grants",        GET,    "/api/v1/collab/grants", "read"},
    {"mctl_check_collab_access",       GET,    "/api/v1/collab/projects/{id}/access", "read"},
    {"mctl_get_collab_identity",       GET,    "/api/v1/collab/identity", "read"},
    {"mctl_create_collab_project",     POST,   "/api/v1/collab/projects", "request"},
    {"mctl_request_collab_invitation", POST,   "/api/v1/collab/projects/{id}/invitations", "request"},
    {"mctl_request_collab_grant",      POST,   "/api/v1/collab/projects/{id}/grants", "request"},
    {"mctl_revoke_collab_grant",       DELETE, "/api/v1/collab/grants/{id}", "deescalate"},
    {"mctl_leave_collab_project",      DELETE, "/api/v1/collab/projects/{id}/members/{prn}", "deescalate"},
}
```

`(s *Server) collabTools() []server.ServerTool` builds one tool per row; each handler looks up its row by name and
fills the template with validated, `url.PathEscape`d values, so a handler cannot reach a path not in the table. A
package test asserts the table has eleven distinct names and every tool built maps to its row.

Arguments:
- `mctl_get_collab_project`: `project_id` (cprj_).
- `mctl_check_collab_access`: `project_id`, `operation` (non-empty string, sent as `?operation=` via
  `url.Values`).
- `mctl_create_collab_project`: `tenant`, `title` (required strings; tenant shape left to REST, which validates it).
- `mctl_request_collab_invitation`: `project_id`, `recipient_principal` (prn_), `expires_at` (validated locally
  with `time.Parse(time.RFC3339)`, sent as given), `idempotency_key` (non-empty, sent as given).
- `mctl_request_collab_grant`: `project_id`, `grantee_principal` (prn_), `operation`, `expires_at`,
  `idempotency_key`.
- `mctl_revoke_collab_grant`: `grant_id` (cgr_).
- `mctl_leave_collab_project`: `project_id` only; member = `auth.UserFromContext(ctx).PrincipalID()`, refused
  locally when empty.
- No tool accepts or sends `owner_principal` / `owner_tenant`. Arguments not of type string are refused (same
  approach as `workitems.go`).

Annotations: the six reads `ReadOnlyHint(true)`, `DestructiveHint(false)`; the three requests `ReadOnlyHint(false)`,
`DestructiveHint(false)`, `IdempotentHint` true for invitation/grant only; the two de-escalations
`DestructiveHint(true)`. Request tool descriptions say the record is pending, that the person must open the returned
`decide_url` and sign in, and that the tool cannot decide.

Results: the REST body is returned unchanged as `mcplib.NewToolResultText(string(body))`. For request tools the
helper `checkDecideURL(body)` decodes `decide_url` if present and refuses (tool error
`collab_decide_url_untrusted`) unless it starts with `auth.ConnectBaseURL + "/collab/"`; a request tool response
with no `decide_url` on 201/200 is also refused for invitation and grant (fail closed). No tool constructs a URL.
REST errors become `mcplib.NewToolResultError("<code>: <message>")`.

Id shapes: `collab.go` holds `collabProjectIDRe`, `collabGrantIDRe`, `collabPrincipalRe` mirroring
`internal/collab/ids.go` (which may not be touched).

### 3. Registration (`internal/mcp/connect.go`)

`NewConnectMCPServer` calls `srv.AddTools(s.collabTools()...)` before the existing `connectExtraTools` hook, so all
three middlewares (audience outermost) wrap every collaboration tool. The main `NewMCPServer` in `server.go` is not
touched; the eleven tools exist only in `collabTools()`.

### 4. Tests (`internal/mcp/collab_test.go`, `connect_isolation_test.go`)

Harness in `mcp_test`: `httptest.Server` serving `api.NewRouter(api.Options{OAuthServer: o (ConnectReady,
PrincipalMode), AuthMiddleware: <validate JWT, WithUser, WithToken>, Connect: &api.ConnectRoutes{Ready: true, MCP:
srv.NewConnectStreamableHTTPHandler()}, CollabStore: fakeStore, TenantAuthzMode: api.TenantAuthzPrincipal,
PrincipalMembership: fakeRoles, AuditLog: audit.NewLogger()})`, `srv := mctlmcp.NewServer(ts.URL, "")`; tokens
forged as in `isoToken` with a principal claim and the Connect audience. The fake `api.CollabStore` records every
call. A recording wrapper around the router records method + path + Host of every loopback request.

Test plan (mapping to parent tests):
- T14: exact name set of the production Connect registry; none in main registry; real tool-to-REST round trip for
  every tool with `Host: connect.mctl.ai` recorded; wrong-audience token refused at the HTTP gate and in the
  registry; right token on the main host never reaches a Connect tool.
- T10 (tool level): walk `collabToolRoutes` and the recorded requests: no path under `/collab/`, none containing
  `confirm`, `accept` or `decline`, no `PATCH`, and the recorded set equals the table; the registry exposes no tool
  whose name contains `confirm`, `accept`, `approve`, `activate` or `decline`.
- Helper properties, each with a named mutation it kills: JSON body and content type; `<code>: <message>`;
  redirect not followed (backend answers 302 to a recording server that must see zero hits); only
  `TokenFromContext` is sent (server built with `apiToken = "SERVICE"`, backend asserts never seen); empty token
  errors with zero requests.
- Arguments: missing/ill-typed/ill-shaped ids, bad `expires_at`, empty `idempotency_key` give tool errors with zero
  REST calls; `expires_at` and `idempotency_key` arrive byte-identical in the fake store's call; ids with `/` or
  `..` refused; leave sends the caller's own principal regardless of any extra argument; no body contains
  `owner_principal` / `owner_tenant`.
- decide_url: fake returns normal body -> URL passed through unchanged; a test backend returning
  `https://evil.example/collab/...` or `https://connect.mctl.ai/other` -> tool error, URL absent from result.
- Dark invariant: `Ready: false` -> Connect `/mcp` tools/list and tools/call answer 503 `connect_unavailable`;
  `Ready: true`, MCP mounted, no `Collab`, no `CollabStore` -> each of the eleven tools returns `IsError` and the
  test fails if any reports success.
- Regression: `TestNewMCPServer_ToolCount` unchanged and passing; the main registry name set has no `collab` tool.

Mutation run (per-slice T13): before merge, run each listed mutation manually (remove `CheckRedirect`, restore the
`apiToken` fallback, drop the empty-token check, drop the decide_url prefix check, drop `url.PathEscape`/id check,
register one tool in the main registry, drop `connectAudienceMiddleware`) and record which test fails in the PR
description. The docs entry is appended by M1e2.

## Alternatives

1. Register the tools through `connectExtraTools`: rejected by the M1e1 contract; the hook is test-only and would
   leave production empty or require production code to set a test hook.
2. Reuse `doRequest` / `effectiveToken` for the loopback: rejected; it follows redirects, loses `collab_*` codes,
   and falls back to `apiToken`, which on the stdio binary would send a service credential as the caller.
3. Use the merged `api.collabHarness`/`fakeCollab` by moving them to an exported test package: rejected; it means
   editing `internal/api` test code owned by M1c. A small fake inside `internal/mcp` tests implements the exported
   `api.CollabStore` interface instead.
4. Have tools build the `decide_url` from the returned id: rejected by the frozen contract (only REST supplies it,
   from the canonical constant).

## Platform impact

- No migration, no new env var, no helm or deployment change, no flag. `cmd/api/connect.go` still has
  `const ready = false`, so production `connect.mctl.ai` keeps answering 503 and the eleven tools are unreachable
  until M1e2.
- Backward compatibility: the main MCP registry, `TestNewMCPServer_ToolCount`, `docs/portal-allowlist.json`,
  `internal/auth`, `internal/collab`, `connect_host.go` and the REST API are unchanged. `connectRequest` loses its
  `apiToken` fallback; its only caller is the M1b test, which sends a context token.
- Resource impact: one extra `http.Client` value sharing the existing transport; negligible.
- Risks and mitigations:
  - A tool path escaping its template: validated id shapes + `url.PathEscape` + route table + recorded-request test.
  - Untrusted redirect or decide_url relayed to the user: redirects disabled; decide_url prefix check.
  - Service credential leaking as caller: no fallback; test with a set `apiToken`.
  - Id regex drift from `internal/collab`: test uses ids in the real shape produced by the fake from the same
    pattern; drift is caught when M1e2's end-to-end run uses the real store.
  - Loopback calls exhausting a shared per-IP bucket: already exempted in `connectRouter`
    (`skipLoopbackRateLimit`); a test makes more than 120 loopback calls in a minute only if cheap, otherwise this
    is left to the #1237 tests.
