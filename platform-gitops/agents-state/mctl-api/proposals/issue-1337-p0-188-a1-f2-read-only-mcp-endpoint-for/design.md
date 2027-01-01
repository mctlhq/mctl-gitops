# Design: issue-1337-p0-188-a1-f2-read-only-mcp-endpoint-for

## Current state

mctl-api already has every building block A1 needs, but no orchestrator projection.

- **Main MCP registry.** `internal/mcp/server.go` (`NewMCPServer`) serves platform tools at
  `/mcp` on the main router (`internal/api/router.go`, around line 1540). Its tool count is
  pinned by `TestNewMCPServer_ToolCount` in `internal/mcp/server_test.go` against
  `recordedHints`.
- **Isolated second registry with its own audience (Connect).** `internal/mcp/connect.go`
  (`NewConnectMCPServer`) builds a separate `mcp-go` server that registers only
  collaboration tools. Its outermost middleware is `connectAudienceMiddleware`, which
  re-checks `auth.User.IsConnectAudience()` inside the registry. `internal/auth/connect.go`
  holds the reserved host and RFC 8707 resource as code constants (`ConnectHost`,
  `ConnectResource`, `ConnectMetadataURL`), never settings. `internal/api/connect_host.go`
  (`withConnectHost`, `connectRouter`) routes only by Host. It answers 503
  `connect_unavailable` while not ready and serves protected-resource metadata, a bearer
  gate, `AuthMiddleware` and `connectHostAudienceGate`. `internal/api/connect_audience_gate.go`
  refuses a Connect token on every main-router route. `cmd/api/connect.go`
  (`deriveConnectReady`, `configureConnect`) opens Connect only when the flag, principal mode
  and the store are all present.
- **Exact-audience classification at verification.** `internal/auth/oauth_server.go`
  (around lines 2786-2830) classifies `aud` with an ordered `switch`. The Connect resource
  must be the only audience. Glovo is exact. Downstream resources are refused as API tokens.
  The verifier sets private flags (`payload.connect`, `payload.glovo`) that the token itself
  cannot set. `internal/auth/oauth_resource.go` refuses the Connect resource at authorize
  while `ConnectReady` is false (`ErrConnectNotReady`, an `invalid_target`).
- **Principal plus CIMD client binding.** `internal/auth/oauth_downstream.go`
  (`BridgeReadPolicy`, `CheckBridgeReadRequest`, `checkBridgeReadGrant`) restricts one
  resource to a single owner principal and a single CIMD client, checked at code issue,
  token and refresh. The scope is bound to the grant (`bridgeGrantPrefix`). CIMD itself is
  `internal/auth/cimd` plus `internal/auth/oauth_cimd.go` (`IsCIMDClient`,
  `CIMDAdvertised`).
- **Grant pointer in the token, resolved live.** Glovo tokens carry `tgr`/`stn`/`tgk`
  claims (`jwtPayload` in `oauth_server.go`). They are dropped on every other audience, and
  the grant is loaded by a resolver rather than trusted from the token
  (`auth.User.TeamGrant`, `internal/auth/oauth_teamgrant.go`). Access tokens default to
  `AccessTokenTTL` 1 h. `RevokePrincipalSessions` revokes refresh families but cannot reach
  an already-issued access token.
- **Write-only machine identity confined to one route group.** `internal/auth/bridge_provider.go`
  defines the bridge-provider principal (`service:bridge-provider:<ref>`). It has a pinned
  issuer, subject and audience (`PinClaims`), static tokens for tests only, and no
  production issuer assumed. `internal/api/handlers_bridge.go` (`bridgeProviderGate`,
  `readStrictJSON` with `DisallowUnknownFields` and a body bound) confines it to
  `/api/v1/bridge/*` (router.go line 850).
- **Audit.** `internal/audit/logger.go` `audit.Entry` (UserID, PrincipalID, Operation,
  Parameters, Status, RefusalCode). `Handlers.logAudit` writes it. `internal/audit/redact.go`
  exists, but redaction is not the control here: the allowlist is.
- **Review receipts.** `internal/reviewreceipts` distinguishes `AssuranceAdvisory` from
  independent receipts (`GateAdvisoryOnly`). A1 results must never enter that store.
- **Schema style.** Feature stores own their DDL as `CREATE TABLE IF NOT EXISTS` in a
  package `schema.go` (for example `internal/collab/schema.go`) and use their own DB URL
  env (`COLLAB_DB_URL`, `COMMERCE_DB_URL`).
- **Existing tenancy-free status principal.** `internal/mcp/dialogs_status.go` shows the
  filter plus middleware pair (`dialogsStatusToolFilter`, `dialogsStatusMiddleware`) used to
  confine a principal to one tool. It does not log or echo refused argument values.
- **Bridge-host data shape (F1 side, read from the report).** A task record has no owner
  field. `readHealth` returns `unknown` when the health observation is missing, malformed
  or stale. Existing readers call `thread/resume`, so none can be reused unchanged. Nothing
  in mctl-api reads Valkey or the Codex socket today, and this proposal keeps it that way.

Deployed state checked:
- `mctl_list_services(team=admins)`: mctl-api is not a catalogue service there (only
  mctl-agents-worker*, mctl-design, mctl-docs, mctl-support, mctl-web, umami).
- `platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml`: image tag `4.188.0`,
  `replicaCount: 2`. Ingress hosts are `api.mctl.ai` and `connect.mctl.ai` (paths `/mcp`
  and collab). `TENANT_AUTHZ_MODE: "principal"`, `OAUTH_CIMD_ACCEPT` and
  `OAUTH_CIMD_ADVERTISE` are `"true"`, and `OAUTH_CIMD_ALLOWED_HOSTS` includes
  `chatgpt.com`. `COLLAB_ENABLED` and `COLLAB_UI_ENABLED` are `"true"`.
- Same file: no `OAUTH_MCP_RESOURCES` entry and no `MCTL_BRIDGE_ENABLED` were found by grep.
  `mctl-api-secrets.yaml` also has no `OAUTH_MCP_RESOURCES` reference. So no `bridge_read`
  policy appears to be deployed. This is "not found in these files", not proof that it is
  unset elsewhere.
- `platform-gitops/services/labs/claude-remote/values.yaml` and README: claude-remote runs
  in `labs` with image tag `0.31.0` and Valkey events env. It is not the Mac mini bridge
  host, which is outside gitops and was not observed.
- No `ORCH_STATUS_*` setting exists anywhere, as expected for a new feature.

## Proposed solution

A new package, `internal/orchstatus`, plus thin wiring in auth, mcp, api and cmd. The
feature is dark unless `ORCH_STATUS_ENABLED=true` and every readiness input is present.

```text
bridge host publisher --PUT (publisher principal, epoch+seq)--> /api/v1/orchestrator-status/projection
                                                            |  (main router, confined group)
                                                            v
                                     Postgres: orch_publisher_state | orch_projection
                                               orch_projection_tasks | orch_released_results
                                               orch_read_grants
                                                            ^
ChatGPT --OAuth (CIMD, aud = orch resource, ogr claim)--> orch host /mcp  (isolated registry, 3 tools)
```

### 1. Resource, audience and grant (internal/auth)

- New file `internal/auth/orchstatus.go` with code constants, Connect style: `OrchHost`,
  `OrchResource` (`https://<host>/mcp`) and `OrchMetadataURL`. The placeholder host is
  `orch.mctl.ai`; see Open questions. It also defines `NormalizeOrchHost` and
  `ErrOrchNotReady` (an `invalid_target`).
- `OAuthServer` gains `OrchReady bool` and an `OrchPolicy{Principals []string; ClientID
  string}`, validated like `BridgeReadPolicy`. The client must be a CIMD client, CIMD must
  be advertised, every principal must pass `ValidPrincipalID`, and the resource must not
  collide with Connect, Glovo, support, downstream resources or the base URL (extend
  `ValidateConnectCollisions`). Unlike `bridge_read`, `private_key_jwt` is not required,
  because ChatGPT is expected to be a public PKCE client. The auth method is checked to
  equal the one in the policy.
- Authorize, code and token issue (`oauth_resource.go`, `oauth_server.go`). For
  `resource=OrchResource`, refuse with `ErrOrchNotReady` when not ready. Refuse unless the
  principal is on the list and the client id equals the policy. On consent, create a row in
  `orch_read_grants` (`ogr_` id) and bind it to the refresh session (tagged resource, as
  `bridgeGrantPrefix` does). Mint the access token with `aud=[OrchResource]`, a scope of
  exactly `orch:read`, a new `ogr` claim and `exp <= min(AccessTokenTTL, 1h)`. On refresh,
  re-check the list, client and grant status. A revoked grant refuses the refresh without
  minting.
- Verification. Add an `OrchResource` case to the `aud` switch, ordered before the
  downstream and API cases and next to Connect. A mixture is `aud_mismatch`; exact sets the
  private `payload.orch`. Drop `ogr` on every other audience (as `tgr` is dropped).
  `auth.User` gains `IsOrchAudience()` and `OrchGrant() (id string, ok bool)`.

### 2. Live grant and principal check on every call (internal/orchstatus/grants.go)

`GrantStore.Check(ctx, grantID, principalID, clientID)` returns `ok`, `revoked`, or an
error (unknown). It reads `orch_read_grants` by id and requires `revoked_at IS NULL`, a
matching principal and a matching client, and that the principal is still on the live
`ORCH_STATUS_PRINCIPALS`. A definite no is `unauthorized`; a read error is `unavailable`.
Because this runs on every tool call, revocation takes effect on the next call (A1-6)
without waiting for token expiry. Revocation paths:
- admin REST `POST /api/v1/orchestrator-status/grants/{id}/revoke` (human admin only, as in
  `handlers_glovo_allowlist.go`), and `.../principals/{principal_id}/revoke-all`;
- `RevokePrincipalSessions` also revokes that principal's orch grants;
- removing the principal from `ORCH_STATUS_PRINCIPALS` (takes effect at the next call after
  rollout).

### 3. Isolated MCP registry (internal/mcp/orch_status.go)

`(*Server).NewOrchStatusMCPServer()` follows `NewConnectMCPServer`. It is
`server.NewMCPServer("mctl-orch-status", ...)` with middleware in this order:
1. `orchAudienceMiddleware`: refuses unless `IsOrchAudience()` and `aud` is exactly
   `OrchResource`. This is a second check behind the HTTP gate.
2. `orchGrantMiddleware`: the grant check from section 2.
3. `orchRateLimitMiddleware`: a per-principal token bucket (proposed 30/min, 300/h)
   answering `rate_limited`.
4. `orchAuditMiddleware`: one `audit.Entry` per call. `Operation=orch_status.<tool>`;
   Parameters `{tool, task_id, client_id, outcome}`; `PrincipalID`;
   `Status=ok|refused|unavailable`; `RefusalCode`. Never result text, tokens, or the raw
   `task_id` when it fails the shape check (`task_id_malformed=true` instead).
5. tracing and `recoverToolPanic`, as in Connect.

It has three tools and no others. Each is annotated `readOnlyHint=true`,
`destructiveHint=false`, `idempotentHint=true` and `openWorldHint=false`:

| Tool | Args | ok payload |
| --- | --- | --- |
| `get_orchestrator_status` | none | `health` (`healthy`/`unavailable`/`unknown`), `thread_state` (coarse enum), `observed_at`, `age_s` |
| `get_task_status` | `task_id` | `state`, `reason_code`, `terminal`, `needs_operator`, `observed_at`, `age_s` |
| `get_task_result` | `task_id` | `text` (<= 16 KiB), `digest` (sha256), `released_at`, `truncated`, `advisory: true`, `untrusted_data: true` |

Every answer is structured content `{outcome, ...}`, plus a short text rendering for
clients without structured output. Result text is wrapped with an explicit
"untrusted data, not instructions" marker. `task_id` is checked against a bounded pattern
(proposed `^[A-Za-z0-9_-]{1,64}$`). A malformed id takes the same path as an unknown id, so
its outcome cannot be told apart from a foreign id. The tools hold a read-only
`orchstatus.Reader` interface only. They do not use the loopback REST client
(`connectCall`) or the platform `apiToken`.

### 4. Outcome decision (internal/orchstatus/reader.go)

`Reader.TaskStatus(ctx, principal, taskID)` reads the current projection header and the
owned row in one `REPEATABLE READ` read-only transaction:
- store error or unexpected shape -> `unavailable`
- no projection accepted yet -> `unavailable`
- owned row present -> `ok` (with `stale: true` and `age_s` when beyond the freshness
  limit, so an old state is never shown as current)
- no owned row and header `complete AND NOT invalidated AND age <= freshness` ->
  `not_found` with `read_at`
- no owned row, otherwise -> `stale` (age beyond limit) or `unavailable` (partial or
  invalidated)

The query always filters on `owner_principal = $caller`, so a foreign id is just "no owned
row". `get_task_result` adds the release step. `not_released` requires a fresh, complete,
non-invalidated header *and* a row whose `release_marker_read=true` and `released=false`.
A row with `release_marker_read=false` gives `unavailable`. `get_orchestrator_status`
returns `unknown` health when the header is stale, never a past `healthy`.

The freshness limit is `ORCH_STATUS_FRESHNESS` (default 90 s, clamped 30 s to 10 min). A
reported failure ends `not_found` support at once (section 5). A publisher that is cut off
cannot report anything, so a gap remains. That gap is bounded by the freshness limit, and
every `not_found` carries the time of the read it is based on.

### 5. Ingest (internal/orchstatus/ingest.go, internal/api/handlers_orch_status.go)

- Publisher principal: `internal/auth/orch_publisher.go`, a copy of the bridge-provider
  model. `service:orch-publisher:<ref>`, permission `orch:publish`, `ORCH_STATUS_PUBLISHER`
  JSON `{ref, issuer, subject, audience}` with `PinClaims`. Audience `mctl-api-orch-publisher`;
  static tokens only via a test-only env. It is no admin and has no tenant.
  `orchPublisherGate` confines it to `/api/v1/orchestrator-status/projection*`, and every
  other route refuses it, MCP included.
- `PUT /api/v1/orchestrator-status/projection`. The body is bounded (proposed 512 KiB
  total) and decoded strictly (`readStrictJSON` style, unknown fields refused). The schema
  is the F1 contract, mirrored as Go types plus a JSON Schema fixture in
  `internal/orchstatus/schema/`. Fields: `epoch`, `seq`, `observed_at`,
  `source_read {id, version_before, version_after}`, `health {state, thread_state}`,
  `tasks[] {task_id, owner_principal, state, reason_code, terminal, needs_operator}`, and
  `results[] {task_id, owner_principal, release_marker_read, released, released_at, text,
  truncated, digest}`. Enums are closed. The max counts are 500 tasks and 50 results. Text
  is at most 16 KiB, and `digest` must equal sha256 of `text`. A task without
  `owner_principal` refuses the whole push. Validation runs before any write, and a refusal
  increments `mctl_orch_status_push_refused_total{reason}`.
- Complete-read rule. `complete = version_before == version_after` and both are present.
  A push that is not complete is still accepted for `ok` reads. Its header is stored with
  `complete=false`, so it never supports `not_found` or `not_released`. The publisher's own
  flag is never trusted; see Open questions for the F1 proof.
- Writer order, in one transaction. Run
  `UPDATE orch_publisher_state SET last_seq=$seq, last_accepted_at=now() WHERE binding='default'
  AND active_epoch=$epoch AND publisher_ref=$ref AND last_seq < $seq RETURNING 1`. Zero rows
  means refuse (`stale_epoch`, `replayed_seq`, or `not_active_publisher`) and roll back.
  Otherwise replace the projection header, tasks and results for the binding, and commit.
  `orch_publisher_state` is never touched by retention, so ordering survives deletion of
  the projection.
- `POST /api/v1/orchestrator-status/projection/failure {epoch, seq, reason_code}` is
  ordered the same way. It sets `invalidated=true` on the header, which ends `not_found`
  and `not_released` support until the next complete push.
- Publisher replacement: admin-only
  `POST /api/v1/orchestrator-status/publishers/activate {publisher_ref}` increments
  `active_epoch` and records the ref. From that moment, pushes of the older epoch are
  refused, also before the new publisher's first push.
- Audit: `orch_status.push` and `orch_status.push_failure` rows with epoch, seq, counts and
  outcome. No body is stored in audit.

### 6. Store (internal/orchstatus/schema.go)

The store uses its own `ORCH_STATUS_DB_URL` (no fallback to `AUDIT_DB_URL`, as
`MCTL_BRIDGE_ENABLED` already does for its store). It has five tables:
`orch_publisher_state`, `orch_projection` (header: epoch, seq, observed_at, received_at,
complete, invalidated, health, thread_state), `orch_projection_tasks`,
`orch_released_results` (`text BYTEA` with a 16 KiB CHECK, digest, released_at, truncated,
release_marker_read, released) and `orch_read_grants`. `CREATE TABLE IF NOT EXISTS` is
applied at startup only when enabled. An expirer tick deletes projection and result rows
older than `ORCH_STATUS_RETENTION` (default 7 d) and expired revoked grants, and keeps
publisher state.

### 7. HTTP wiring (internal/api)

- `orch_host.go`: `OrchRoutes{Ready bool; MCP http.Handler}`. The outer host wrapper
  becomes host dispatch over the Connect and orch hosts (`withConnectHost` is generalized,
  and Connect behavior is unchanged). The orch router mounts protected-resource metadata
  at `/.well-known/oauth-protected-resource` and `/.well-known/oauth-protected-resource/mcp`,
  a bearer gate with a `WWW-Authenticate` that names `OrchMetadataURL`, `AuthMiddleware`,
  `orchHostAudienceGate`, a request timeout and `POST/GET/DELETE /mcp`. Nothing else is
  mounted there; any other path answers 404. When not ready, it answers 503
  `orch_status_unavailable`.
- `orch_audience_gate.go`: an `orchAudienceGate` on the main router's authenticated group
  and on the Connect router refuses an orch-audience token with 401 (a copy of
  `connectAudienceGate`, with a refusal metric).
- Ingest and admin routes are added to the main router as described in section 5.

### 8. cmd/api

`cmd/api/orch_status.go`: `deriveOrchReady(in)` requires `ORCH_STATUS_ENABLED=true`,
`TENANT_AUTHZ_MODE=principal`, a built store, a non-empty `ORCH_STATUS_PRINCIPALS`, a valid
`ORCH_STATUS_CLIENT_ID` that is a CIMD client with CIMD advertised, and a parsed
`ORCH_STATUS_PUBLISHER`. Otherwise it logs the first failing reason and the surface stays
dark. The helm chart gets the env keys commented out with defaults off. No gitops value is
changed by this proposal.

### Mapping to the report's tests

- A1-4: section 4 decision table (foreign, unknown and malformed ids, across fresh, stale
  and partial projections).
- A1-5: section 1 (verification and audience gates).
- A1-6: section 2.
- A1-12: section 5 writer order.
- A1-13: complete-read rule plus the failure route.
- A1-14: release-marker rule in section 4.
- A1-15: strict schema in section 5.

## Alternatives

1. **Add the three tools to the main `/mcp` registry behind a scope.** This is rejected.
   The report's NO-GO for F2 is "access can rest only on the shared `mctl` scope". It would
   also put the tools next to write tools in the same registry and the same audience, which
   breaks the isolation and mutation tests.
2. **Downstream resource with `bridge_read` (a separate MCP server verifying mctl-api
   tokens through JWKS).** This is rejected for A1. It needs a new deployed component.
   Offline JWKS verification cannot see a revocation before token expiry, so A1-6 would fail
   without an extra introspection call. `bridge_read` also requires `private_key_jwt`,
   which ChatGPT as a public client does not use. The report's option A explicitly reuses
   the existing endpoint, CIMD and audit.
3. **Read Valkey directly from mctl-api, with no push.** This is rejected. It would give
   mctl-api (and transitively the edge) a credential into the bridge store, which holds
   payloads, audit and slot text. It also inherits the store's "wrong shape becomes empty
   list" behavior that the report flags. The push keeps the allowlist on the host and lets
   mctl-api refuse anything else at the schema.
4. **Path on `api.mctl.ai` instead of a dedicated host.** This is viable and left as an open
   question. A dedicated host reuses the proven Connect host-dispatch isolation and is
   unreachable until DNS and ingress are added at the release gate, which is an extra
   off-by-default layer. A path avoids DNS work but puts the endpoint inside the main
   router's middleware stack.

## Platform impact

- **Migrations.** There are five new tables in a dedicated database, created only when the
  feature is enabled. No existing table changes. The OAuth refresh-session resource tag
  reuses the existing column (as `bridgeGrantPrefix` does). An older build cannot resolve
  the tag and refuses the session, so a rollback fails closed.
- **Backward compatibility.** With the flag off, no route, tool or authorize behavior
  changes. The main registry tool count is unchanged (`TestNewMCPServer_ToolCount`
  untouched). New verification cases only refuse tokens that carry the new resource, and
  none exist today.
- **Resources.** These are negligible: one small Postgres database, one per-call indexed
  read, and an expirer tick. Pushes are at most every few seconds and at most 512 KiB.
- **Risks and mitigations.**
  - Prompt injection via released text: the text is marked untrusted. Damage is limited
    server-side because there is only a task id argument, data is owner-only, no list of ids
    is returned, calls are rate limited and audited, and no write tool exists.
  - Id probing: there is one decision table with no owner-dependent branch, and the same
    outcome for foreign, unknown and malformed ids.
  - Stale data shown as current: every answer carries `age_s`, and health degrades to
    `unknown` beyond the freshness limit.
  - Failed reads read as absence: every store error is `unavailable`, and `not_found` needs
    a fresh, complete, non-invalidated projection.
  - Rogue or replayed publisher: a pinned identity, epoch and sequence checks in one
    transaction, and state that outlives the projection.
  - Token confusion across surfaces: exact audience at verification, gates on all three
    routers, and a re-check inside the registry.
  - Advisory mistaken for a review receipt: `advisory: true` in every result, and no code
    path to `internal/reviewreceipts`.
- **Release gates (not in this proposal).** These are DNS and ingress for the host, the
  publisher issuer and credential, Vault values for the env, the ChatGPT connector
  registration, `ORCH_STATUS_ENABLED=true`, and host tests. Each needs a separate GO.

## Open questions

- Final resource host or path (placeholder `orch.mctl.ai`).
- ChatGPT CIMD `client_id` and token endpoint auth method.
- The F1 complete-read proof format (assumed `source_read.version_before/version_after`).
- The freshness limit (90 s assumes a 30 s publisher timer).
- The publisher identity issuer (none assumed; static test tokens only).
- Rate limit values (30/min and 300/h proposed).
- Deployed state gaps: the Mac mini bridge host and any `OAUTH_MCP_RESOURCES` value outside
  the two gitops files read were not observed.
