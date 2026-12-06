# Design: issue-1236-feat-agent-connect-m1b-connect-endpoint

Parent: mctl-gitops `e3571ca5`, `issue-1230-feat-agent-connect-m1-native-mcp-onboard/`, digest
`sha256:055d11950112d4576cc8462b3968d3ed0b64d8e20b1e1e4b4be16b1063c948fb`. This slice implements parent tasks 1
and 2b, that is parent design section 6 (Connect endpoint, audience admission and discovery contract, routing
and readiness table, token lifecycle, dark states) for the surfaces that exist before M1c. It does not
redesign M1. Where the code at the pinned SHA and the parent text differ, the difference is listed under Open
questions in requirements.md.

## Current state

Audited at mctl-api `6655fe204903aa05ebf74a99b83889161240c3c5`, the same SHA as the parent's audit.

Resource resolution and token lifecycle
- `internal/auth/oauth_resource.go` `ResolveResource`: no value, or one naming this API (`namesThisAPI`: access
  audience, `BaseURL`, `BaseURL/mcp`), is the default audience; then the support resource, the Glovo link
  resource and the Glovo resource (both gated by `GlovoReady()`, else `ErrGlovoNotReady`, an
  `ErrInvalidTarget`), then downstream resources; anything else is `ErrInvalidTarget`. More than one value is
  `ErrInvalidTarget`.
- `FlowResource` stores `""` for the default resource. `sessionAudience` re-resolves a code's or refresh
  session's stored resource at mint time, so a resource disabled since issue mints nothing.
- `oauth_server.go` `ExchangeCodeForResource` (around line 1702) refuses a requested resource that differs from
  the code's (`the code was issued for a different resource`), and `RefreshAccessTokenForResource` (around line
  1960) does the same for a session. With no requested resource both mint for the stored one. So resource
  preservation and mismatch refusal already exist generically; Connect inherits them once `ResolveResource`
  knows it.
- `oauth_handlers.go` maps `ErrInvalidTarget` to `invalid_target` at authorize (line ~214) and token (~586).

Verifier and identity
- `oauth_server.go` `verifyAccessToken` (lines ~2472-2578): after signature, `iss == BaseURL` and expiry, a
  non-empty audience goes through a switch: downstream (refused, even mixed), Glovo link (refused), Glovo
  (exact singleton only, `len != 1` refused, sets `payload.glovo`), support (wins over an API entry, sets
  `payload.support`), otherwise the audience must merely CONTAIN `accessAudience()`, else `aud_mismatch`. An
  empty audience is refused for non-HS256 or with `RequireAud` (`OAUTH_JWT_REQUIRE_AUD`, default false);
  otherwise it is the aud-less grace and counted by `oauthJWTAudlessAccepted`.
- `ValidateJWT` (~2237) copies `payload.Audience` to `u.tokenAudience` (aud-less becomes the access audience)
  and sets `supportAudience` / `glovoAudience`.
- Federation path: `internal/auth/provider_localoauth.go` line 63 builds `Claims{... TokenAudience,
  SupportAudience, GlovoAudience ...}`; `internal/auth/federation.go` lines ~86-94 declare them;
  `internal/auth/oidc.go` `userFromVerified` (~1440-1460) copies them back for both the GitHub and Principal
  providers. Any new audience flag must be carried on all three, or it is silently dropped.
- Accessors on `auth.User`: `TokenAudience()` (oidc.go ~1582), `IsSupportAudience()`, `IsGlovoAudience()`
  (~1602-1606), `ActingPrincipal()` (oidc.go ~611, relayed surface principal), `DelegatingAgent()`,
  `IsAgent()` / `AgentRunID()` (`internal/auth/agent.go` ~104-157, agent run marker), `PrincipalID()` /
  `Identity()` (`principal.go` ~120-138). There is no Connect accessor.

Routing and gates
- `internal/api/router.go` `NewRouter` (line 507) builds one chi router. Public OAuth group (~604-620) serves
  `/.well-known/oauth-authorization-server`, `/.well-known/jwks.json`, and `handleProtectedResourceMeta` at
  both `/.well-known/oauth-protected-resource` and `/.../mcp`. The authenticated group (~729) runs
  `opts.AuthMiddleware`, then `glovoAudienceGate` and `supportAudienceGate` first, then the join gates, and
  mounts `/mcp` (~1457-1480) from `opts.MCPServer.NewStreamableHTTPHandler()`.
- At the end (~1483) `if opts.GlovoBasket.complete() { return h.withGlovoBasketHost(r) }`.
  `internal/api/glovo_basket.go` `withGlovoBasketHost` (~102) compares `hostOnly(r)` to the configured host and
  serves a separate chi router (`glovoBasketRouter`: own metadata at root and `/mcp`, own
  `glovoBasketBearerRequired`, `AuthMiddleware`, `glovoBasketAudienceGate`). `hostOnly` lowercases, strips ANY
  port and a trailing dot: too lenient for a reserved host that must reject non-443 ports.
- `glovo_audience_gate.go` `glovoAudienceGate` and `support_audience_gate.go` `supportAudienceGate`: confine a
  restricted-audience token with 401 `invalid_token` plus a Prometheus refusal counter. No code rewrites
  `r.Host` or trusts `X-Forwarded-Host` (grep over `internal/api`, `cmd/api`).
- `handleProtectedResourceMeta` (`oauth_handlers.go` ~137): `resource` = `BaseURL` or `BaseURL/mcp` by path
  suffix, `authorization_servers` = [`BaseURL`], `scopes_supported` = [`mctl`]. Tested by
  `oauth_handlers_test.go` `TestHandleProtectedResourceMeta_*` (shape, not bytes).
- 401 discovery: `oidc.go` auth middleware `writeErr` (~1129) calls `writeUnauthorizedOAuth(w, msg,
  oauth.BaseURL, r.URL.Path)` (~1569), which always points at the main `BaseURL` metadata. A Connect-host 401
  produced by that middleware would therefore name the wrong document.

MCP
- `internal/mcp/server.go`: `Server` holds `apiURL` (loopback `http://localhost:<port>` via
  `NewInProcessServer`, used by `cmd/api/main.go` line 1270) and `publicURL`. `NewMCPServer` (~276) registers
  every tool with middlewares (owner-only filter, tracing, receipt, scope). `NewStreamableHTTPHandler` (~239)
  is stateless and forwards the request context (user + raw token). `doRequest` (~2849) sets the bearer; no
  caller sets `req.Host`. `server_test.go` `TestNewMCPServer_ToolCount` pins the main count to
  `recordedHints`.
- ChatGPT connector: not a separate surface; `cmd/api/main.go` ~2099 allowlists the
  `https://chatgpt.com/connector/oauth/*` redirect, and it uses the main `/mcp`.

Wiring
- `cmd/api/main.go`: `NewRouter(mctlapi.Options{... GlovoBasket: glovoBasketRoutes ...})` (~1552);
  `TENANT_AUTHZ_MODE` parsed and validated (~2175, ~2419, ~2545). No Connect, collab or `connect.mctl.ai`
  string exists anywhere in `internal/`, `cmd/`, `helm/` or `docs/`.

Deployed state checked:
- `mctl_get_service_config team=admins service=mctl-api`: error "service not found: admins/mctl-api".
- `mctl_list_services team=admins`: complete (argocd ok), 8 catalogue services; mctl-api is not among them
  (deployed outside the tenant catalogue).
- `$MCTL_GITOPS_ROOT/services/*/mctl-api`: no such path in this checkout.
- grep for `connect.mctl.ai` over `$MCTL_GITOPS_ROOT/services` and `$MCTL_GITOPS_ROOT/tenants`: no match, so no
  ingress or DNS-related values reference the host today (consistent with "no DNS, ingress or activation").
- Parent spec `.status.yaml` in this checkout: approval `content_digest` equals the digest the issue cites.
- Gap: mctl-api's deployed env (`TENANT_AUTHZ_MODE`, `OAUTH_JWT_REQUIRE_AUD`, `BaseURL`, Glovo basket host)
  could not be observed. The design depends only on code defaults and a startup collision check; this is a gap,
  not an absence.

## Proposed solution

### A. Constants and readiness (`internal/auth/connect.go`, new)

- `const ConnectHost = "connect.mctl.ai"`, `const ConnectResource = "https://connect.mctl.ai/mcp"`,
  `const ConnectMetadataURL = "https://connect.mctl.ai/.well-known/oauth-protected-resource/mcp"`.
  The Connect audience is `ConnectResource` (as Glovo's audience is its resource).
- `var ErrConnectNotReady = fmt.Errorf("%w: connect resource not ready", ErrInvalidTarget)`.
- `OAuthServer.ConnectReady bool` field, set once by `cmd/api/main.go` from the same value the router gets.
- `NormalizeConnectHost(raw string) (isConnect bool, ok bool)`: lowercase; if the hostname part (via
  `net.SplitHostPort` when a colon is present) equals `ConnectHost`: no port or port `443` is `(true, true)`;
  any other port, an empty port, a trailing dot or an unparsable value is `(true, false)`. Every other host is
  `(false, true)`. Pure function, table-tested, independent of any setting.
- `ValidateConnectCollisions()`: refuses when `BaseURL`, `accessAudience()`, `SupportResource`,
  `GlovoResource`, `GlovoLinkResource` or any downstream resource normalizes to `ConnectResource` or has host
  `ConnectHost`. Called at startup next to `ValidateSupportResource`.

### B. `ResolveResource` (`oauth_resource.go`)

After the `namesThisAPI` check and the https check, before support: if `normalizeIssuer(v) ==
normalizeIssuer(ConnectResource)` return `ConnectResource` when `ConnectReady`, else `ErrConnectNotReady`.
`https://connect.mctl.ai` (no `/mcp`) falls through to `ErrInvalidTarget`. Nothing else changes, so
`FlowResource`, `sessionAudience`, `ExchangeCodeForResource` and `RefreshAccessTokenForResource` give Connect
preservation, mismatch refusal and disabled-refusal (including for a session issued while ready) for free. Tests
prove it rather than new code.

### C. Verifier (`oauth_server.go` `verifyAccessToken`, `ValidateJWT`)

- New first case in the audience switch: `case payload.Audience.contains(ConnectResource):` refuse with
  `aud_mismatch` unless `len(payload.Audience) == 1`; then set `payload.connect = true`. Being first, it also
  covers `[connect, downstream]`, `[connect, glovo]`, `[connect, support]` and `[connect, default]`, and the
  default branch can no longer see a Connect entry. Defense in depth: the default branch additionally refuses an
  audience containing `ConnectResource` (dead code unless the first case is removed, which is exactly what the
  mutation run checks).
- Verification of a Connect token does NOT depend on `ConnectReady`: a token minted while ready stays
  confinable after a flip to not ready; the not-ready host answer (503) and refresh refusal stop its use.
- The aud-less branch is unchanged; an aud-less token never sets `connect`.
- `jwtPayload.connect bool` (unexported, set by verification only). `ValidateJWT` sets `u.connectAudience`.
- `Claims.ConnectAudience bool` in `federation.go`, filled in `provider_localoauth.go` line 63 and copied in
  `oidc.go` `userFromVerified` for both the GitHub and Principal providers.
- `func (u *User) IsConnectAudience() bool` next to `IsGlovoAudience`. Gates also check
  `TokenAudience()` contains `ConnectResource`, so a dropped flag on some future provider still fails closed.

### D. Main-router gate (`internal/api/connect_audience_gate.go`, new)

`connectAudienceGate` modelled on `glovoAudienceGate`, registered FIRST in the authenticated group of
`router.go` (before `glovoAudienceGate`). A caller with `IsConnectAudience()` or a token audience containing
`ConnectResource` gets 401 `invalid_token` ("this token's audience is the Connect resource; it is not valid for
this route") and increments `mctl_connect_audience_refusals_total{route_class}`. There is no allowlist on the main
router because, per the routing table, the Connect MCP endpoint and `/api/v1/collab/*` are mounted only on the
Connect router; this covers the main `/mcp` and every main REST route, and so every main MCP tool's loopback call.

### E. Host wrapper and Connect router (`internal/api/connect_host.go`, new)

Router option: `Options.Connect *ConnectRoutes` with `Ready bool`, `UIEnabled bool`, `MCP http.Handler`,
`Collab http.Handler` (M1c mounts it; nil here), `Pages http.Handler` (M1d; nil here). Nil options mean not ready.

`withConnectHost(main)` is ALWAYS applied, as the outermost wrapper, after the existing
`withGlovoBasketHost` wrap at the end of `NewRouter`, so the reserved host can never reach the basket router
either. Behaviour, which is parent design section 6 for this slice:

1. `isConnect, ok := auth.NormalizeConnectHost(r.Host)`; `isConnect && !ok` -> 400 `connect_host_invalid`.
2. `isConnect` and not ready -> 503 `connect_unavailable` for every path and method (MCP, metadata,
   `/api/v1/collab/*`, `/collab/*`, anything else).
3. `isConnect` and ready -> the Connect router:
   - `GET /.well-known/oauth-protected-resource` and `/.well-known/oauth-protected-resource/mcp` ->
     `handleConnectResourceMeta`: identical body `{resource: ConnectResource, authorization_servers: [BaseURL],
     scopes_supported: ["mctl"]}` built from constants and `OAuthServer.BaseURL`, never from the request.
   - `/mcp` (GET, POST, DELETE): `connectBearerRequired` (401 with `WWW-Authenticate: Bearer
     resource_metadata="<ConnectMetadataURL>"`) -> `AuthMiddleware` -> `connectHostAudienceGate` (403
     `collab_audience_refused` unless Connect audience) -> `opts.Connect.MCP`, or 503 `connect_unavailable` when
     nil (no fallback).
   - `/api/v1/collab/*`: same chain, then `opts.Connect.Collab` or 404 when nil.
   - `/collab/*`: `opts.Connect.Pages` when `UIEnabled` and non-nil, else 404 (wrapper rule only; end-to-end in
     M1d, T17).
   - everything else, including `/.well-known/oauth-authorization-server`, `/.well-known/jwks.json`, `/oauth/*`,
     `/api/v1/*` and `/healthz`: 404.
   - Middlewares mirror `glovoBasketRouter`: RequestID, `clientMetaMiddleware`, Recoverer, `securityHeaders`,
     metrics, per-IP `httprate`.
4. not `isConnect` and path is `/api/v1/collab` or under `/api/v1/collab/` or `/collab/` -> 404 before the main
   router, so no later slice can expose collab surfaces on another host by accident.
5. otherwise -> `main.ServeHTTP` unchanged.

Correct 401 hint behind `AuthMiddleware`: an invalid bearer on the Connect host is rejected by the shared auth
middleware, whose `writeUnauthorizedOAuth` uses the main `BaseURL`. Add
`auth.WithResourceMetadataURL(ctx, url)`; the Connect router sets it before `AuthMiddleware`, and
`writeUnauthorizedOAuth` uses it when present. Without the context value the function's output is unchanged
byte-for-byte (covered by the baseline in task 2).

`decide_url` construction is not in this slice; the canonical base constant
`https://connect.mctl.ai` is exported for M1c/M1d.

### F. Isolated MCP registry shell (`internal/mcp/connect.go`, new)

- `func (s *Server) NewConnectMCPServer() *server.MCPServer`: name `mctl-connect`, tool capabilities on,
  middlewares: `recoverToolPanic`, tracing, and `connectAudienceMiddleware` (refuses a call whose context user is
  not `IsConnectAudience()`). It registers no production tool in M1b. Test builds use an unexported
  `connectExtraTools` hook to register a stub tool that performs a loopback REST call.
- `func (s *Server) NewConnectStreamableHTTPHandler() http.Handler`: stateless, same context function as the main
  handler.
- A Connect-only HTTP client helper `connectRequest(ctx, method, path)` that builds the request against `apiURL`
  (fixed loopback) and sets `req.Host = auth.ConnectHost`, forwarding the caller's token through `doRequest`.
  Used by the test stub now and by the eleven tools in M1e. It never resolves public DNS.
- `NewMCPServer` and `TestNewMCPServer_ToolCount` are untouched; `docs/portal-allowlist.json` untouched.

### G. Wiring (`cmd/api/main.go`)

- `connectReady := false` with a comment that M1e (parent task 7) derives it from `COLLAB_ENABLED` and principal
  mode; no env var is read here. Set `oauthServer.ConnectReady = connectReady` and pass
  `Connect: &mctlapi.ConnectRoutes{Ready: connectReady, MCP: mcpSrv.NewConnectStreamableHTTPHandler()}`.
- Startup refuses `ValidateConnectCollisions()` failures and a Glovo basket host equal to `ConnectHost`.
- One log line at startup: `connect: not ready (COLLAB_ENABLED not wired until M1e); connect.mctl.ai answers 503`.

### H. Docs

`docs/collaboration.md` section "Connect contract audit" (parent task 1 DoD): SHA, the functions listed in
Current state, the routing table reference, and the recorded mutation run results (task 11).

## Alternatives

1. Reuse `hostOnly` and plug Connect into `withGlovoBasketHost`. Dropped: `hostOnly` accepts any port and a
   trailing dot, so `connect.mctl.ai:8443` would be routed somewhere; the parent requires 400 and never the main
   router. A separate normalizer keeps the Glovo behaviour byte-identical.
2. One allowlist gate (`connectAudienceGate` admitting `/mcp` and `/api/v1/collab/*`) on a single shared router,
   choosing the registry by Host inside the `/mcp` handler. Dropped: Host would then participate in which tools a
   token reaches on a shared route tree, and a Connect token would be admitted on the main `/mcp` path; two
   routers with two opposite gates make Host select only, and the token decide.
3. Read `COLLAB_ENABLED` now. Dropped for this slice: with no collab handlers or tools, "ready" would expose only
   metadata and an empty registry while adding a flag the parent assigns to M1e. Open question records it.
4. Make `verifyAccessToken` reject Connect tokens unless `ConnectReady`. Dropped: a token outstanding at a flip
   would then look unknown rather than Connect, and a future gate bug could misclassify it; keeping
   classification static and enforcing readiness at the host wrapper and at mint/refresh is safer.

## Platform impact

- Migrations: none. No DB, scope, issuer, service, DNS, ingress or helm value change.
- Backward compatibility: requests with Host `connect.mctl.ai` (no DNS exists, none in gitops) change from "main
  router" to 503 or 400; every other host's behaviour is unchanged. The verifier change only affects tokens whose
  audience contains `ConnectResource`, which no running server can mint today (`ResolveResource` answered
  `invalid_target` for it). Main registry, support, Glovo facade and basket, and ChatGPT connector paths are
  unchanged and covered by regression tests plus the byte-for-byte discovery baseline.
- Resource impact: one string comparison per request in the outermost wrapper; one in-process MCP server with no
  tools.
- Risks and mitigations:
  - Audience confusion (Connect token on main, or admin default token on Connect): first-in-switch exact
    singleton check, two gates, in-registry check, flag carried on both auth paths plus `TokenAudience` fallback;
    T11/T16 both directions; mutation run T13.
  - Host bypass (port, case, trailing dot, absolute-form URI, HTTP/2 `:authority`, `X-Forwarded-Host`): one
    normalizer, outermost wrapper, forwarded headers ignored; T12/T14 cover each.
  - Wrong 401 discovery hint on the Connect host: context override; baseline proves main hint unchanged.
  - Startup misconfiguration (BaseURL or a resource on the Connect host): startup refusal.
  - Regression of existing discovery: golden baseline recorded at the pinned SHA in the first commit.
