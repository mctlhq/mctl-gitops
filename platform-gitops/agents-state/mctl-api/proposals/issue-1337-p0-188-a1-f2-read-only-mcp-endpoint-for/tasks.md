# Tasks: issue-1337-p0-188-a1-f2-read-only-mcp-endpoint-for

Everything below is code and tests only, with `ORCH_STATUS_ENABLED` off by default. There
is no gitops, DNS, ingress, Vault, connector registration or host step.

- [ ] 1. F1 contract fixture: add `internal/orchstatus/schema/projection.v1alpha1.json`,
  Go types in `internal/orchstatus/types.go`, and valid and invalid fixtures under
  `internal/orchstatus/testdata/`. They cover epoch, seq, observed_at, source_read, health,
  tasks and results, with closed enums and size limits. — DoD: the schema and the Go strict
  decoder agree on every fixture, and the file header names it a mirror of the F1 contract
  pending F1 confirmation.
- [ ] 2. Store and DDL (depends on 1): add `internal/orchstatus/schema.go` (five tables,
  `CREATE TABLE IF NOT EXISTS`, 16 KiB CHECK on result text) and `store.go` with `Ingest`,
  `ReportFailure`, `ActivatePublisher`, `Expire`, and a read-only `Reader` interface. —
  DoD: the Postgres tests pass under `go test -p 1`, publisher state survives `Expire`, and
  `Reader` exposes no write method.
- [ ] 3. Writer order and validation (depends on 2): in a single transaction, conditionally
  update `orch_publisher_state` (epoch equal, seq greater, ref equal), then replace the
  projection. Apply strict validation before the write, the complete-read rule
  (`version_before == version_after`), the failure route that sets `invalidated`, and the
  `mctl_orch_status_push_refused_total{reason}` metric. — DoD: T6 to T9 pass, and each has a
  recorded mutation that turns it red.
- [ ] 4. Outcome decision (depends on 2): implement the `Reader` decision table in
  `internal/orchstatus/reader.go` for task status, task result and orchestrator status, with
  `ORCH_STATUS_FRESHNESS` (default 90 s, clamped). — DoD: T1 to T3 and T10 pass. No branch
  depends on whether a foreign owner exists.
- [ ] 5. Grants (depends on 2): add `internal/orchstatus/grants.go` with `Create`, `Check`,
  `Revoke` and `RevokePrincipal`. `Check` returns ok, revoked, or an error. — DoD: T5 passes,
  and a read error maps to `unavailable`.
- [ ] 6. Auth resource and audience (depends on 5): add `internal/auth/orchstatus.go`
  (constants, `NormalizeOrchHost`, `ErrOrchNotReady`, `OrchPolicy` validation and
  collisions). Add the orch case to the `aud` switch in `oauth_server.go` (exact only, next
  to Connect). Add the `ogr` claim, dropped on other audiences, and `User.IsOrchAudience()` /
  `User.OrchGrant()`. Handle authorize, code, token and refresh for the orch resource
  (principal list, client id, auth method, grant creation and binding, exp <= 1 h, scope
  `orch:read`). Extend `RevokePrincipalSessions` to revoke orch grants. — DoD: T4 and T11
  pass, and the existing Connect, Glovo, support and bridge_read auth tests are unchanged
  and green.
- [ ] 7. Publisher principal (depends on 6): add `internal/auth/orch_publisher.go`, modeled
  on `bridge_provider.go` (`ORCH_STATUS_PUBLISHER`, `PinClaims`, test-only static tokens).
  Add `orchPublisherGate` in `internal/api`. — DoD: the publisher principal is refused on
  every route except the ingest routes, MCP included (T12).
- [ ] 8. Isolated MCP registry (depends on 4, 5, 6): add `internal/mcp/orch_status.go`
  (`NewOrchStatusMCPServer`, `NewOrchStatusStreamableHTTPHandler`). Apply middleware in the
  order audience, grant, rate limit, audit, tracing, recover. Register three annotated tools
  with only a `task_id` argument and add the untrusted-data marker and `advisory: true`. —
  DoD: T13 passes; `TestNewMCPServer_ToolCount` is unchanged; a new
  `TestNewOrchStatusMCPServer_ToolCount` pins exactly three tools.
- [ ] 9. HTTP wiring (depends on 7, 8): add `internal/api/orch_host.go` (host dispatch
  generalized from `withConnectHost`, orch router, metadata, 503
  `orch_status_unavailable`) and `internal/api/orch_audience_gate.go` (on the main and
  Connect routers). Add `handlers_orch_status.go` for the ingest, failure, publisher
  activation and grant revoke routes (admin only for the last two). — DoD: T4 and T12 pass,
  and the existing Connect host tests are green.
- [ ] 10. cmd/api wiring (depends on 9): add `cmd/api/orch_status.go` with
  `deriveOrchReady` and `configureOrchStatus`, the expirer tick, and the helm chart env keys
  commented out with defaults off. — DoD: T14 passes, and with no `ORCH_STATUS_*` env the
  process behaves exactly as before.
- [ ] 11. Audit (depends on 8, 9): add `orch_status.<tool>`, `orch_status.push`,
  `orch_status.push_failure`, `orch_status.publisher_activate` and
  `orch_status.grant_revoke` rows. They carry no result text, tokens or raw bodies. — DoD:
  T15 passes.
- [ ] 12. Docs: add `docs/orchestrator-status.md` covering the contract, outcome table,
  gates, env, the mutation run list and the release gates still owed. Include an explicit
  statement that the result is advisory and not a review receipt. — DoD: the reviewer can
  map every guard to a test and a mutation.

## Tests

Each negative test is paired with a mutation that removes the real guard (not the expected
value) and turns it red. The mutation list is recorded in `docs/orchestrator-status.md`.
`ABSENT`, `ERROR` or "could not run" are never counted as `DENIED`.

- [ ] T1. A1-4: a foreign principal's id, an unknown id and a malformed id, against a fresh
  complete projection, all give the same `not_found` with `read_at`. Against a stale
  projection and a partial (`complete=false`) one, all three give the same `stale` or
  `unavailable`. Mutations: drop the owner filter; drop the freshness or complete check.
- [ ] T2. A1-14: a result whose release marker was not read gives `unavailable`. A result
  from a stale projection gives `stale`. Neither ever gives `not_released`. A read marker
  with `released=false` on a fresh complete projection gives `not_released` with no text.
  Mutation: ignore `release_marker_read`.
- [ ] T3. A released result returns exact bytes, a matching sha256, `truncated`,
  `advisory: true` and the untrusted marker. Output is never over 16 KiB.
- [ ] T4. A1-5 and scope: tokens for the default API, Connect, Glovo, support and downstream
  audiences on the orch `/mcp` give 401 and no tool runs. An orch token on main `/mcp`, a
  main REST route and the Connect router gives 401. A mixed `[orch, api]` audience is refused
  at verification. An expired token gives 401. An orch token with the wrong client id gives
  401. Mutations: remove the orch case from the `aud` switch; remove `orchAudienceGate`;
  remove `orchAudienceMiddleware`.
- [ ] T5. A1-6: revoke the grant between two calls with the same unexpired token, and the
  second call is `unauthorized`. Removing the principal from the list has the same effect. A
  grant store error gives `unavailable`. Mutation: skip `GrantStore.Check`.
- [ ] T6. A1-12: an out-of-order seq, a replay of an accepted seq, an old-epoch push after
  activation but before the new publisher's first push, and the same cases after `Expire`
  deleted the projection. Every one is refused, counted, and leaves the projection
  unchanged. Mutation: drop `last_seq < $seq` or the epoch predicate.
- [ ] T7. A1-13: after a complete projection, a failure report or a mixed read
  (`version_before != version_after`) is followed by no `not_found`, only `stale` or
  `unavailable`. With no further pushes, `not_found` holds only within the freshness limit
  and carries the read time. Mutations: ignore `invalidated`; trust a client "complete"
  flag.
- [ ] T8. A1-15: an unknown field, a wrong type, an out-of-enum value, a task without an
  owner, a result over 16 KiB, a digest mismatch and a body over the limit are each refused,
  counted, and leave the projection unchanged. Mutation: disable `DisallowUnknownFields` or
  the owner check.
- [ ] T9. Concurrency: two pushes with the same seq run in parallel and exactly one is
  accepted (Postgres test).
- [ ] T10. A store read error and an unexpected shape give `unavailable`, never `not_found`
  or an empty answer. A1-8 is covered on the mctl-api side.
- [ ] T11. Authorize for the orch resource while not ready gives `invalid_target` and
  nothing is minted. A non-listed principal or another client is refused at code issue and
  at refresh. The minted `exp` is at most 1 h. `ogr` forged onto a default-audience token is
  dropped.
- [ ] T12. Isolation of the publisher: the publisher token on `/mcp`, the orch `/mcp`, a
  read tool and any other REST route is refused. A human or admin token on the ingest route
  is refused.
- [ ] T13. Registry isolation and mutation negatives: the orch registry lists exactly the
  three tools. Each takes at most `task_id`, and an extra argument is refused. No main or
  Connect tool name is callable (it answers "not found"). An import-graph test shows
  `internal/orchstatus` and `internal/mcp/orch_status.go` import no Kubernetes, Argo,
  Temporal, GitHub, Vault, `os/exec`, `net.Dial` or `internal/reviewreceipts` package, and
  never use the loopback `connectCall` or `apiToken`.
- [ ] T14. Feature off: with no `ORCH_STATUS_*` env, the orch host answers 503, the ingest
  routes answer 503, authorize for the resource gives `invalid_target`, and every existing
  router test is unchanged. Each missing readiness input names its reason.
- [ ] T15. Audit: a canary secret, path and slot text in a synthetic result push are absent
  from audit rows, logs and refusal messages. Tool rows carry the principal, client, tool,
  task id, outcome and time.
- [ ] T16. Rate limit: calls beyond the per-principal budget give `rate_limited` and are
  audited. Another principal is unaffected.

## Rollback

The feature is dark by default, so rollback is configuration first:
1. Set `ORCH_STATUS_ENABLED` to anything but `true`. The orch host and ingest answer 503,
   and authorize refuses the resource.
2. Revoke all grants (`POST /api/v1/orchestrator-status/principals/{id}/revoke-all`) so
   outstanding tokens fail on the next call even if the flag is flipped back by mistake.
3. Remove the publisher identity, and on the host side stop the publisher (F1).
4. Code rollback: revert the release. Refresh sessions tagged for the orch resource fail
   closed on an older build (unresolvable resource), and the dedicated database can be
   dropped. No existing table was changed. Keep audit rows.

Nothing on the orchestrator or Codex changes in any of these steps. B/F6 stays on HOLD.
