# Tasks: issue-1236-feat-agent-connect-m1b-connect-endpoint

Slice M1b of mctlhq/mctl-api#1230; parent tasks 1 and 2b (parent design section 6). Parent spec: mctl-gitops
`e3571ca5`, digest `sha256:055d11950112d4576cc8462b3968d3ed0b64d8e20b1e1e4b4be16b1063c948fb`. No DNS, ingress,
helm value, flag activation or live client setup. Every commit carries an `Agent:` trailer.

- [ ] 1. Contract audit note (parent task 1): re-read at the implementation SHA `verifyAccessToken`,
  `ValidateJWT`, `provider_localoauth.go` claims, `oidc.go` `userFromVerified`, `User.TokenAudience`,
  `IsSupportAudience`, `IsGlovoAudience`, `ActingPrincipal`, `DelegatingAgent`, `IsAgent`/`AgentRunID`,
  `withGlovoBasketHost`/`hostOnly`, `writeUnauthorizedOAuth`, `NewInProcessServer`/`doRequest`. — DoD: section
  "Connect contract audit" in `docs/collaboration.md` naming the SHA and these functions; any drift from design.md
  "Current state" recorded there before coding.
- [ ] 2. Discovery baseline, committed BEFORE any behaviour change (depends on 1): golden test
  `internal/api/discovery_baseline_test.go` that records the exact bytes (status, headers that matter, body) of
  main-host `/.well-known/oauth-protected-resource`, `/.well-known/oauth-protected-resource/mcp`,
  `/.well-known/oauth-authorization-server`, the main `/mcp` unauthenticated 401 (`WWW-Authenticate` included),
  and the Glovo basket host metadata and 401 with a complete `GlovoBasketRoutes` fixture. — DoD: golden files
  under `internal/api/testdata/discovery/` generated at the pinned SHA; test green before and unchanged after
  every later task (the before/after proof the issue requires).
- [ ] 3. Constants, readiness and host normalizer `internal/auth/connect.go` (depends on 1): `ConnectHost`,
  `ConnectResource`, `ConnectMetadataURL`, `ErrConnectNotReady`, `OAuthServer.ConnectReady`,
  `NormalizeConnectHost`, `ValidateConnectCollisions`. — DoD: table tests for the normalizer (case, `:443`,
  `:80`, `:8443`, empty port, trailing dot, IPv6-looking and garbage values, other hosts) and for every collision.
- [ ] 4. `ResolveResource` Connect branch (depends on 3). — DoD: ready resolves exactly `ConnectResource`;
  not ready is `ErrConnectNotReady` (an `ErrInvalidTarget`); `https://connect.mctl.ai`, other paths, http,
  fragment and two values are `ErrInvalidTarget`; existing `oauth_resource` tests unchanged.
- [ ] 5. Verifier and identity (depends on 3): first-in-switch exact-singleton Connect case,
  default-branch refusal of a Connect entry, `jwtPayload.connect`, `ValidateJWT`, `Claims.ConnectAudience` in
  `federation.go`, `provider_localoauth.go`, `oidc.go` `userFromVerified` (GitHub and Principal cases),
  `User.IsConnectAudience()`. Aud-less grace untouched. — DoD: unit tests for singleton accept, every mixture
  refused with `aud_mismatch`, aud-less and empty never Connect, flag preserved on both auth paths.
- [ ] 6. Main-router `connectAudienceGate` in `internal/api/connect_audience_gate.go`, registered first in the
  authenticated group of `router.go`, with `mctl_connect_audience_refusals_total` (depends on 5). — DoD: Connect
  token gets 401 `invalid_token` on `/mcp` and a sample of REST routes on the main host; existing gate tests pass.
- [ ] 7. 401 hint override: `auth.WithResourceMetadataURL` and its use in `writeUnauthorizedOAuth` (depends on 3).
  — DoD: without the context value output is byte-identical (task 2 golden green); with it the header names the
  override.
- [ ] 8. `withConnectHost`, `ConnectRoutes` option, Connect router, `handleConnectResourceMeta`,
  `connectBearerRequired`, `connectHostAudienceGate` (403 `collab_audience_refused`), 503 `connect_unavailable`,
  400 `connect_host_invalid`, other-host 404 for `/api/v1/collab*` and `/collab/*`, applied as the outermost
  wrapper in `NewRouter` after the Glovo basket wrap (depends on 4, 6, 7). — DoD: the routing table of parent
  design section 6 holds for every row that exists in this slice (tests T12, T14, T16).
- [ ] 9. Isolated registry shell `internal/mcp/connect.go`: `NewConnectMCPServer`,
  `NewConnectStreamableHTTPHandler`, `connectAudienceMiddleware`, Connect-only loopback helper setting
  `req.Host = auth.ConnectHost`, test-only stub hook (depends on 5). — DoD: zero production tools;
  `TestNewMCPServer_ToolCount` and `docs/portal-allowlist.json` unchanged.
- [ ] 10. Wiring in `cmd/api/main.go`: `connectReady := false` (no env read), set on `OAuthServer` and
  `ConnectRoutes`, startup refusal on collisions (including Glovo basket host), one startup log line (depends on
  3, 8, 9). — DoD: default boot test shows Connect host 503 and every other existing test green; helm golden
  unchanged.
- [ ] 11. Mutation run (T13 audience share) and docs (depends on 2-10): apply each mutation listed in T13 by hand,
  run the suite, revert. — DoD: results table (mutation, failing test names) appended to
  `docs/collaboration.md`; `go fmt`, `go vet`, `golangci-lint`, `go test -p 1 ./...` clean.

## Tests

All offline, real HTTP dispatch through `NewRouter` (httptest) unless stated; tokens are minted by a test
`OAuthServer` with HS256 and with an asymmetric key set. Principals: A (non-admin human), ADM (platform admin), an
agent run token of A, a relayed caller for A. "Stand-in collab route": a test `ConnectRoutes.Collab` handler
echoing the caller, used because M1c does not exist yet.

- [ ] T11. Audience, both directions. (a) A Connect token (A, and ADM) is refused with 401 `invalid_token` on main
  `/mcp` (initialize and tools/list and tools/call), on a sample of main REST routes (whoami, tenants, work items,
  support-relayed routes, Glovo facade routes) and on the Glovo basket host `/mcp`, with Host = main host and with
  Host spoofed to `connect.mctl.ai` where routing allows. (b) A default-audience token (A and ADM), a support
  token, a Glovo token, a downstream token, an aud-less HS256 grace token and an agent run token are refused with
  403 `collab_audience_refused` on Connect `/mcp` and on the stand-in collab route. (c) A Connect token reaches
  the Connect `/mcp` and the stand-in route.
- [ ] T12 (host and routing part). Not ready: every path and method on `connect.mctl.ai`,
  `CONNECT.MCTL.AI` and `connect.mctl.ai:443` answers 503 `connect_unavailable`, including `/mcp`, both metadata
  paths, `/api/v1/collab/x`, `/collab/x`, `/oauth/token`, `/healthz`; no request reaches the main router (asserted
  with a sentinel main handler) or the Glovo basket router. `connect.mctl.ai:80`, `:8443`, `connect.mctl.ai:`,
  `connect.mctl.ai.` and malformed values answer 400 `connect_host_invalid` in both readiness states. Ready:
  paths outside the table answer 404; `/collab/*` 404 with the UI flag off or no page handler; Connect `/mcp`
  with nil handler answers 503 (no fallback). Any other host: `/api/v1/collab*` and `/collab/*` 404 in both
  states; an unknown Host gains nothing. `X-Forwarded-Host: connect.mctl.ai` on the main host does not select the
  Connect router. `scopes_supported` unchanged; portal allowlist test unchanged. Default `main.go` wiring is not
  ready.
- [ ] T13 (audience share). Documented manual mutation run; each mutation must make at least one of T11, T14,
  T16 fail: (1) drop `len == 1` in the Connect verifier case; (2) move the Connect case after the default case;
  (3) drop the default-branch Connect refusal together with (2); (4) remove `connectAudienceGate` from the main
  group; (5) make `connectHostAudienceGate` pass every token; (6) drop `connectAudienceMiddleware` from the Connect
  registry; (7) drop `ConnectAudience` from `provider_localoauth.go` claims; (8) accept any port in
  `NormalizeConnectHost`; (9) drop the readiness check in `ResolveResource`.
- [ ] T14 (isolation and Host independence; eleven-tool listing is M1e). The Connect registry lists no tool of the
  main registry and the main registry lists no Connect stub tool; a wrong-audience token with a spoofed Host
  `connect.mctl.ai` is refused; a Connect token on the main host never reaches Connect tools; the test stub tool
  performs a real loopback HTTP round trip to the stand-in collab route through `withConnectHost` with
  `req.Host = connect.mctl.ai` (no DNS) and succeeds with a Connect token, and the same call is refused with a
  default-audience token and when the Host is not the Connect host (404).
- [ ] T16. Discovery and token lifecycle. Ready: unauthenticated and invalid-bearer Connect `/mcp` answer 401 with
  exactly `Bearer resource_metadata="https://connect.mctl.ai/.well-known/oauth-protected-resource/mcp"`; root and
  `/mcp` metadata on the Connect host are byte-identical, with resource `https://connect.mctl.ai/mcp` and
  authorization server `BaseURL`; `/.well-known/oauth-authorization-server` and `/.well-known/jwks.json` on the
  Connect host 404. `ResolveResource` accepts exactly the advertised value and refuses `https://connect.mctl.ai`.
  The task 2 baseline (main and Glovo basket discovery) is unchanged. Signed tokens (HS256 and EdDSA/ES256) with
  `[connect, default]`, `[connect, support]`, `[connect, glovo]`, `[connect, downstream]`, missing and empty
  audiences are never Connect and the mixtures are refused. Authorization-code exchange and refresh with Connect
  preserve the resource; a Connect code or refresh token asked for the default resource, and the reverse, is
  `invalid_target`; with Connect not ready the Connect resource is `invalid_target` at authorize, exchange and
  refresh, including for a session started while ready.
- [ ] R1. Regression: the full existing suite (main MCP, support audience, Glovo audience, Glovo basket e2e,
  OAuth handlers, `TestNewMCPServer_ToolCount`, portal allowlist) passes unmodified.

## Rollback

Nothing is activated: Connect is hard-wired not ready, so the only observable change is that requests with Host
`connect.mctl.ai` (which has no DNS or ingress) answer 503 or 400 instead of reaching the main router, and that
tokens with a Connect audience, which no server could mint before, are confined. To roll back, revert the slice's
commits (or the release); there is no schema, flag, scope or gitops state to restore, and no outstanding Connect
tokens can exist because the resource was never resolvable in a deployed build.
