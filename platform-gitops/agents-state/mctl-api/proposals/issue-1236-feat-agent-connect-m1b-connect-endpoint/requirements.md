# Agent Connect M1b: Connect endpoint, OAuth audience isolation and reserved-host routing (slice of #1230)

## Context

mctlhq/mctl-api#1236 is slice M1b of the Agent Connect M1 delivery (coordination issue mctlhq/mctl-api#1230,
epic mctlhq/.github#453). The parent specification is authoritative and is not redesigned here:
mctl-gitops merge commit `e3571ca5` (PR #3174),
`platform-gitops/agents-state/mctl-api/proposals/issue-1230-feat-agent-connect-m1-native-mcp-onboard/`,
content digest `sha256:055d11950112d4576cc8462b3968d3ed0b64d8e20b1e1e4b4be16b1063c948fb` (the digest matches the
parent `.status.yaml` approval in this checkout). This slice implements parent task 1 (contract audit note) and
parent task 2b, which is parent design section 6 ("Dedicated Connect endpoint and isolated registry") for the
surfaces that exist before M1c-M1e: the Connect RFC 8707 resource and audience, the exact-singleton audience
admission in the JWT verifier, both-direction audience gates, the reserved host `connect.mctl.ai` with its
routing and readiness table, Connect protected-resource metadata and 401 discovery, token mint and refresh
resource preservation, and a second, isolated MCP registry that registers no production tool yet.

This is the highest-risk slice of M1: it changes the JWT verifier, adds a host wrapper in front of the whole
router and adds a second MCP registry. Its first-class acceptance criterion is therefore that the existing MCP
surfaces (main `/mcp`, support-audience routes, the Glovo facade and basket host, and the ChatGPT connector,
which is the main `/mcp` reached through the `https://chatgpt.com/connector/oauth/*` redirect allowlist in
`cmd/api/main.go`) behave exactly as before, proven by a byte-for-byte discovery baseline and both-direction
audience tests, and that the audience predicates survive a mutation run. Everything stays dark: in this slice
Connect is never ready in a production build, so every request with Host `connect.mctl.ai` answers 503
`connect_unavailable`.

## User stories

- AS a platform owner I WANT a token minted for `https://connect.mctl.ai/mcp` to be useless on every main API
  route and main MCP tool SO THAT the product endpoint can never become a side door into the admin-capable API.
- AS a platform owner I WANT an admin-capable default-audience token to be refused on the Connect surface SO THAT
  the Connect endpoint only ever acts for a token minted for it.
- AS an operator I WANT the reserved Connect host to be served only by the Connect wrapper, and to answer 503
  `connect_unavailable` while Connect is not ready, SO THAT DNS or ingress mistakes can never route Connect traffic
  into the main router or main registry.
- AS a native MCP client (Claude Code, Codex) I WANT a 401 with an exact `resource_metadata` hint and a
  protected-resource document naming the Connect resource and the one existing issuer SO THAT I can discover and
  request the right RFC 8707 resource without any second authorization server.
- AS the M1c/M1d/M1e implementer I WANT the Connect router, audience accessor, routing table and isolated registry
  shell to exist and be tested SO THAT later slices only mount handlers and tools into a surface whose isolation
  is already proven.

## Acceptance criteria (EARS)

Contract audit
- THE SYSTEM SHALL carry a contract audit note (parent task 1) in `docs/collaboration.md` naming the
  implementation SHA and the exact functions audited: where the verified audience, the agent run marker and the
  acting principal are exposed on `auth.User`, and how Host routing works (`withGlovoBasketHost`, `hostOnly`).

Resource and audience
- THE SYSTEM SHALL define the reserved Connect host `connect.mctl.ai` and the Connect resource
  `https://connect.mctl.ai/mcp` as code constants (no `CONNECT_PUBLIC_HOST` or resource setting); the Connect
  access audience SHALL equal the Connect resource.
- WHEN an authorize, token or refresh request names exactly `https://connect.mctl.ai/mcp` WHILE Connect is ready
  THE SYSTEM SHALL resolve it to the Connect audience; WHILE Connect is not ready it SHALL answer `invalid_target`
  and mint nothing.
- IF a request names `https://connect.mctl.ai`, any other path on the Connect host, or the Connect URL with a
  fragment, a non-https scheme or a second resource value THEN THE SYSTEM SHALL answer `invalid_target`.
- THE SYSTEM SHALL NOT add an OAuth scope or issuer: `scopes_supported` stays `["mctl"]` and JWT `iss` stays
  `BaseURL`.
- IF the support resource, the Glovo resource, the Glovo link resource, a downstream resource
  (`OAUTH_MCP_RESOURCES`), the access audience or `BaseURL` (or its `/mcp` endpoint) equals the Connect resource or
  names the Connect host THEN THE SYSTEM SHALL refuse to start.

Verifier
- WHEN a verified JWT's audience contains the Connect resource THE SYSTEM SHALL admit it as a Connect token only if
  the Connect resource is its exact singleton audience; `[connect, default]`, `[connect, support]`,
  `[connect, glovo]`, `[connect, downstream]` and any other mixture SHALL be refused with `aud_mismatch`, and this
  check SHALL run first in the audience switch.
- THE SYSTEM SHALL never admit a token with a missing or empty audience as a Connect token. The existing aud-less
  HS256 grace (accepted as a default API token unless `OAUTH_JWT_REQUIRE_AUD=true`) SHALL NOT change in this
  slice (see Open questions).
- WHEN a Connect token is verified THE SYSTEM SHALL preserve the fact through both the direct `ValidateJWT` path
  and the federation (local OAuth provider) path to `auth.User`, exposed by a read-only
  `(*User).IsConnectAudience()` accessor; no other caller kind SHALL report true.

Audience gates, both directions
- WHEN a Connect token reaches any route of the main router's authenticated group, including `/mcp`, THE SYSTEM
  SHALL refuse it with 401 `invalid_token` before any other gate, whatever the path or method; the Host header
  cannot route such a request elsewhere except to the Connect router, which serves only the Connect surface.
- WHEN a token that is not a Connect token (default audience including an admin principal, support, Glovo,
  downstream, aud-less grace, agent run token) reaches the Connect MCP endpoint or a Connect collab REST route THE
  SYSTEM SHALL refuse it with 403 `collab_audience_refused`.
- THE SYSTEM SHALL decide authorization from the verified token, never from the Host header; Host only selects which
  router, registry and metadata answer.
- WHEN a Connect-registry tool is called THE SYSTEM SHALL check the Connect audience again inside the registry, so
  a Connect registry reached without the HTTP gate still refuses another audience.

Reserved host and routing table (parent design section 6)
- WHEN a request arrives THE SYSTEM SHALL normalize its Host (case-insensitive; an explicit `:443` stripped) before
  any routing; IF the hostname is `connect.mctl.ai` with any other port, an empty port, a trailing dot or a
  malformed value THEN THE SYSTEM SHALL answer 400 `connect_host_invalid` and never reach the main router.
- WHILE Connect is not ready THE SYSTEM SHALL answer every request whose normalized Host is `connect.mctl.ai`
  (MCP, metadata, `/api/v1/collab/*`, `/collab/*` and every other path) with 503 `connect_unavailable`, and SHALL
  never fall back to the main router or main registry.
- WHILE Connect is ready THE SYSTEM SHALL serve on the Connect host only `/mcp`,
  `/.well-known/oauth-protected-resource`, `/.well-known/oauth-protected-resource/mcp`, `/api/v1/collab/*` (when a
  handler is mounted) and `/collab/*` (only when the UI flag is on and a page handler is mounted); every other path
  SHALL answer 404.
- WHILE Connect is ready and the Connect MCP handler is absent THE SYSTEM SHALL answer `/mcp` on the Connect host
  with 503 `connect_unavailable` (no fallback).
- WHEN a request on any other host targets `/api/v1/collab/*` or `/collab/*` THE SYSTEM SHALL answer 404
  whatever the readiness, and the Connect registry and Connect metadata SHALL never be served there.
- IF the reserved host equals the main API host or the Glovo basket host THEN THE SYSTEM SHALL refuse to start.

Discovery
- WHEN an unauthenticated request, or one with an invalid bearer, reaches `/mcp` on the Connect host WHILE Connect
  is ready THE SYSTEM SHALL answer 401 with
  `WWW-Authenticate: Bearer resource_metadata="https://connect.mctl.ai/.well-known/oauth-protected-resource/mcp"`.
- WHILE Connect is ready THE SYSTEM SHALL serve on the Connect host, at both the root and the `/mcp` alias, an
  identical protected-resource document with `resource` = `https://connect.mctl.ai/mcp`,
  `authorization_servers` = [`BaseURL`] and `scopes_supported` = [`mctl`], and SHALL serve no
  authorization-server metadata, JWKS or OAuth endpoint on the Connect host.
- THE SYSTEM SHALL keep the existing discovery documents and 401 hints of the main host (root and `/mcp`
  protected-resource metadata, authorization-server metadata, the main `/mcp` 401) and of the Glovo basket host
  byte-for-byte unchanged, proven against a baseline recorded at the pinned SHA before the first code change.

Token lifecycle
- WHEN an authorization code is exchanged or a refresh token is used THE SYSTEM SHALL mint for the resource the
  flow was issued for, and SHALL refuse a request naming a different resource with `invalid_target` (a Connect
  session never mints a default-audience token and the reverse).
- WHILE Connect is not ready THE SYSTEM SHALL refuse the Connect resource at authorize, code exchange and refresh
  with `invalid_target`, including for a session issued while it was ready.

Isolated registry shell
- THE SYSTEM SHALL provide a second MCP registry constructor next to `NewMCPServer` that registers no production
  tool in this slice and never any tool of the main registry; `TestNewMCPServer_ToolCount` and the main registry
  SHALL be unchanged and no entry SHALL be added to `docs/portal-allowlist.json`.

Default boot
- WHILE running a default build THE SYSTEM SHALL treat Connect as not ready (no environment variable opens it in
  this slice), log exactly one startup line stating why, and otherwise behave exactly as before.

## Out of scope

- Collaboration store, `Access` (M1a), collaboration REST handlers (M1c), decide pages and their ZITADEL client
  (M1d), the eleven collaboration tools, `COLLAB_ENABLED` / `COLLAB_UI_ENABLED` env wiring, helm values and the
  pilot template (M1e). This slice only adds the slots (router options and wrapper rules) those slices mount into.
- DNS, TLS, ingress, any mctl-gitops change, activation of any flag in any environment, live client setup.
- Any change to existing scopes, tenant membership, portal mapping, main MCP tools, the aud-less grace, or the
  support / Glovo audience rules.
- M2 (#1231) and M3 (#1232).

## Open questions

- Readiness in this slice. The parent defines ready as `COLLAB_ENABLED=true` and `TENANT_AUTHZ_MODE=principal`,
  but `COLLAB_ENABLED` wiring is parent task 7 (slice M1e). This proposal adds the readiness input (one value
  computed in `cmd/api/main.go` and passed both to the router and to `OAuthServer`), hard-wires it to not ready in
  this slice and opens it only in tests. If the owner wants `COLLAB_ENABLED` read already in M1b, it is a one-line
  change; it is not done here because no collaboration handler exists to serve.
- Missing audience. Parent T16 says tokens with missing audiences are "refused". At the pinned SHA an aud-less
  HS256 token is accepted as a default API token unless `OAUTH_JWT_REQUIRE_AUD=true` (`verifyAccessToken`,
  `oauth_server.go` around line 2569, `ValidateJWT` maps it to the access audience). Changing that would break
  existing behaviour, so this slice reads the requirement as "never admitted as a Connect token and refused on the
  Connect surface". Recorded as a disagreement, not resolved silently.
- Main-router gate shape. The parent says `connectAudienceGate` lets a Connect token reach only the Connect MCP
  endpoint and `/api/v1/collab/*`. Under the parent's own routing table those are mounted only on the Connect
  router, so on the main router the gate refuses a Connect token on every route; on the Connect router the reverse
  gate admits only Connect tokens. Behaviour is identical; the implementation is two small gates rather than one
  allowlist.
- Status code of the main-router refusal. The parent names 403 `collab_audience_refused` only for the reverse
  direction. This slice mirrors `glovoAudienceGate` and `supportAudienceGate` (401 `invalid_token`) on the main
  router.
- Host edge cases the parent does not name: a trailing dot (`connect.mctl.ai.`) and an empty port
  (`connect.mctl.ai:`) are treated as malformed reserved-host values (400 `connect_host_invalid`), never as another
  host.
- Health probes: `/healthz` and `/readyz` on the Connect host follow the table (503 when not ready, 404 when ready).
  Kubernetes probes use the pod address as Host and are unaffected; confirm no external monitor will probe the
  Connect host.
- Consent wording: the existing consent page is reused for the Connect resource without a Connect-specific label
  in this slice.
- `docs/collaboration.md` may also be created by M1a; whichever slice lands second appends its section.
- Deployed state of mctl-api could not be observed (see design.md); nothing here depends on it.
