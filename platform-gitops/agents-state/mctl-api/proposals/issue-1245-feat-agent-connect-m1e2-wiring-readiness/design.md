# Design: issue-1245-feat-agent-connect-m1e2-wiring-readiness

## Current state

Read at mctl-api `f9c9420` (merge of #1248, M1e1).

- `cmd/api/connect.go` `configureConnect(o *auth.OAuthServer, basket *api.GlovoBasketRoutes, mcp http.Handler)`
  hard-codes `const ready = false`. It sets `o.ConnectReady`, runs `o.ValidateConnectCollisions()`, refuses a
  Glovo basket host equal to `auth.NormalizeConnectHost`'s reserved host, logs
  "connect: not ready (COLLAB_ENABLED not wired until M1e)", and returns `&api.ConnectRoutes{Ready: ready, MCP: mcp}`.
  `cmd/api/connect_test.go` pins that behaviour (`TestConfigureConnectIsNotReadyByDefault`,
  `TestConfigureConnectRefusesCollisions`).
- `cmd/api/main.go:1478` calls `configureConnect(oauthServer, glovoBasketRoutes, mcpSrv.NewConnectStreamableHTTPHandler())`,
  and `main.go:1558` builds `mctlapi.NewRouter(mctlapi.Options{... Connect: connectRoutes, ...})`. Neither
  `CollabStore` nor `CollabPages` is set.
- `internal/api/router.go:338-345` declares `Options.CollabStore CollabStore` and
  `Options.CollabPages *CollabPagesOptions`. `NewRouter` (`router.go:521-531`) mounts
  `h.collabRoutes(opts.CollabStore)` into a copy of `ConnectRoutes.Collab` when the store is non-nil. It mounts
  `h.collabPageRoutes()` into `ConnectRoutes.Pages` when `opts.CollabPages.enabled()`.
- `internal/api/interfaces.go:218` `CollabStore`, with `var _ CollabStore = (*collab.Store)(nil)`.
  `internal/api/collab_decide_page.go:52` `CollabPagesOptions{ProviderName, Issuer, ClientID, ClientSecret,
  Principals, Authz, Flow, Store}`. `enabled()` needs all of these fields.
- `internal/collab/store.go:57` `NewStore(ctx, connStr, opts...)` (pgshared pool), with options
  `WithOwnerRoleReader`, `WithClock` and `WithTimeout`. `collab.OwnerRoleReader` (`access.go:29`) is
  `MemberRolesForPrincipal(tenant, principalID)`, which `*gitops.Reader` implements
  (`internal/gitops/principal_membership.go:157`).
- `internal/mcp/connect.go` `NewConnectMCPServer` registers `s.collabTools()`, the eleven tools from
  `collabToolRoutes` in `internal/mcp/collab.go`. They call the REST API over the loopback with
  `req.Host = connect.mctl.ai`.
- Existing patterns to mirror:
  - `cmd/api/deploy_approval_ui_options.go`: env struct, `*_ENABLED == "true"`, a `missing` list, and nil on any
    missing item.
  - `initStore` (`main.go:2312`): records failures in `storeInitFailures`, which `internal/api/ready.go:137` turns
    into a not-ready `/readyz`.
  - DB URL fallback: `SURFACE_IDENTITY_DB_URL`, else `AUDIT_DB_URL` (`main.go:409, 902`).
  - Principal mode: `cfg.tenantAuthzMode() == mctlapi.TenantAuthzPrincipal` (`main.go:218`), and
    `principalAuthz := cfg.principalAuthz(gitReader)` (`main.go:468`).
- `helm/values.yaml` has no `COLLAB_*` key. It delivers secrets through `envFromSecret`, `envFromExtraSecret` and
  `envFromOptionalSecrets` (lines 156-171). `helm/render_test.go:1287` compares the default render with
  `helm/testdata/default-deployment.golden.yaml`.
- `docs/collaboration.md` has 77 lines (M1b: contract audit, dark endpoint, audience mutation run).
- Postgres-backed collaboration tests skip without `TEST_DATABASE_URL` (`internal/collab/pg_test.go:61`). 68
  test files reference `TEST_DATABASE_URL`.
- Parent specification: mctl-gitops `agents-state/mctl-api/proposals/issue-1230-.../` (tasks 7-9, tests T1-T17,
  design section 5 "Wiring and docs" and the section 6 routing table).

Deployed state checked:
- `mctl_get_service_config(team=admins, service=mctl-api)`: error "service not found: admins/mctl-api". The
  deployed configuration was not observed.
- `$MCTL_GITOPS_ROOT/services/`: tenants `admins`, `karabu`, `labs`, `namax66` and `redloop`. There is no
  `mctl-api` service directory, so its values, `TENANT_AUTHZ_MODE`, DB URLs and secrets were not observed. A grep
  for `mctl-api` found it only as a dependency in other services' values.
- `$MCTL_GITOPS_ROOT/agents-state/mctl-api/proposals/issue-1230*`, `issue-1238*` and `issue-1239*`: read for the
  contract, test list and the M1d/M1e1 hand-off notes. M1e1's design records "Repo `helm/values.yaml`: no
  `COLLAB_*` key yet (M1e2 adds them)".

## Proposed solution

### 1. Env contract (`cmd/api/collab_options.go`, new)

```go
type collabEnv struct {
    Enabled, UIEnabled       bool   // COLLAB_ENABLED, COLLAB_UI_ENABLED == "true"
    DBURL                    string // postgresURL(COLLAB_DB_URL), else AUDIT_DB_URL
    UIClientID, UIClientSecret string // COLLAB_UI_CLIENT_ID / COLLAB_UI_CLIENT_SECRET
}
func collabEnvFromLookup(lookup func(string) (string, bool)) collabEnv
```

Only the exact value `true` enables a flag, as with `DEPLOY_APPROVAL_UI_ENABLED`. The page provider name and
issuer are reused from the existing ZITADEL settings (`OAUTH_ZITADEL_PROVIDER` and its `MCTL_OIDC_PROVIDERS`
entry), so no new issuer variable is added. `config.validate` gains one rule: `COLLAB_ENABLED=true` with no
resolvable DB URL refuses boot.

### 2. Store construction (`main.go`)

Before the `configureConnect` call, and only when `env.Enabled`:

```go
collabStore, err = initStore(initCtx, storeFailures, "collaboration", func(ctx context.Context) (*collab.Store, error) {
    return collab.NewStore(ctx, env.DBURL, collab.WithOwnerRoleReader(gitReader))
})
```

A failure is logged (`slog.Error("collaboration store init failed; connect not ready", "error", err)`) and
recorded in `storeFailures`, which makes `/readyz` not ready. `defer collabStore.Close()` follows the other
stores.

### 3. Readiness (`cmd/api/connect.go`)

The signature becomes `configureConnect(o, basket, mcp, in connectInputs)` with
`connectInputs{Enabled bool; PrincipalMode bool; Store api.CollabStore; StoreErr error}`. A pure
`deriveConnectReady(in) (bool, string)` returns ready only when `Enabled && PrincipalMode && Store != nil`.
Otherwise it returns the first failing reason: `COLLAB_ENABLED not true`, `TENANT_AUTHZ_MODE not principal` or
`collaboration store unavailable: <err>`. `configureConnect` logs one line with that reason. When ready it
returns `&api.ConnectRoutes{Ready: true, MCP: mcp}`, and `main.go` sets `Options.CollabStore = collabStore`.
`NewRouter` then fills `Collab`.

`configureConnect` is the single place that hands out the store. It returns `(routes, store, err)` and returns
an error if `ready` would be true with a nil store, so "ready with nil `Collab`" cannot be built. The existing
collision checks run unchanged, before readiness. The two existing tests are updated for the new signature and
keep their assertions for the default input.

### 4. Decide pages (`collabPagesOptions` in `cmd/api/collab_options.go`)

`collabPagesOptions(cfg, env, principalResolver, principalAuthz, flow, store) *mctlapi.CollabPagesOptions`
returns nil unless Connect is ready and `env.UIEnabled` is true. If any dependency is missing it logs
`collab decide pages disabled` with the `missing` names and returns nil. Otherwise it returns the full struct,
which `main.go` sets as `Options.CollabPages`. `CollabPagesOptions.Store` is the same `*collab.Store`, which
must satisfy `api.CollabPageStore`; a compile-time assertion in the test file checks that.

### 5. Helm

`helm/values.yaml` `env:` gets `COLLAB_ENABLED: "false"` and `COLLAB_UI_ENABLED: "false"`, with a comment block
that names `COLLAB_DB_URL` (optional, falls back to `AUDIT_DB_URL`). The comment also says that
`COLLAB_UI_CLIENT_ID` and `COLLAB_UI_CLIENT_SECRET` arrive only through the existing `envFromSecret` Secret
(ExternalSecret from Vault in mctl-gitops), never as plain values. The chart gets no new template, so the
secret path reuses `deployment.yaml:42` `envFrom`. Regenerate `helm/testdata/default-deployment.golden.yaml`,
and add a render test asserting that the two defaults are `"false"` and that no `COLLAB_UI_CLIENT_SECRET` value
is rendered.

### 6. Boot-level integration test (`cmd/api/connect_boot_test.go`, new)

The test is `TestConnectBootToolToREST`. It extracts the router assembly the test needs into a helper, or calls
the same helpers `main.go` calls (`collabEnvFromLookup`, `configureConnect`, `collabPagesOptions`), and builds
`mctlapi.NewRouter` with a real `collab.Store` on `TEST_DATABASE_URL` and the real
`mcpSrv.NewConnectStreamableHTTPHandler()`. It serves the router on an `httptest` listener that matches the
in-process loopback and mints a Connect-audience token through the OAuth server. Then it calls
`mctl_create_collab_project` followed by `mctl_list_collab_projects` over `/mcp` with Host `connect.mctl.ai`, and
asserts that the project round-trips through the REST handler into Postgres. Companion cases:
`TestConnectBootDarkByDefault` (empty env gives 503), `TestConnectBootNotPrincipalMode` and
`TestConnectBootStoreFailure` (bad DSN: not ready, `storeFailures` lists "collaboration", Connect host 503).
`TestDeriveConnectReady` is table-driven.

### 7. Postgres tests fail, not skip, in the end-to-end run

Add a test helper `requireDB(t)`, local to each package because of package boundaries; it is a one-liner. When
`COLLAB_E2E_REQUIRE_DB=1` it calls `t.Fatal` if `TEST_DATABASE_URL` is unset, and otherwise keeps today's
`t.Skip`. Apply it to the collab Postgres tests (`internal/collab/pg_test.go`,
`internal/api/handlers_collab_pg_test.go`, any M1d/M1e1 pg tests) and to the new boot test. Add a Make target
`test-collab-e2e` that sets the variable and runs `go test -p 1 -count=1 -v` over `./cmd/api ./internal/collab
./internal/api ./internal/mcp -run 'Collab|Connect'`. The PR body records pass and skip counts from
`go test -json` (the count of `"Action":"skip"` must be 0).

### 8. Docs (append-only)

`docs/collaboration.md` keeps lines 1-77 byte-identical. New sections:
- "Wiring and readiness (M1e2)": the env table, the readiness truth table and the store failure behaviour.
- "Tools and scopes": the eleven tools, their REST routes and classes, taken from `collabToolRoutes`.
- "Connecting a client": the Claude Code command (`claude mcp add --transport http mctl-connect
  https://connect.mctl.ai/mcp`) and the Codex remote MCP entry.
- "Onboarding steps": at most 6 steps and at most 15 minutes, both stated as planning targets that were not
  measured.
- "Fence contract for M2/M3": `Access` plus `authority_revision`.
- "Test coverage matrix T1-T17": one row per test with Go test names and the package. T10 cites M1c (REST), M1d
  (pages) and M1e1 (tools). T1 cites the boot test. T13 records the final mutation run done in this slice. A
  final row reads "#1242: not covered".

New `docs/collaboration-pilot-record.md`: a template with the versions (mctl-api SHA, client versions), consent
prompts seen, steps with timestamps and total time, and outcome. It is marked "to be filled only after a
separate release and pilot GO".

## Alternatives

- **Fail startup whenever the store cannot be built.** This is simpler, but one Postgres hiccup during a rollout
  would crash-loop the whole API, including unrelated routes. The existing convention (`initStore` plus
  `/readyz`) already keeps a broken pod out of traffic. Dropped, but kept for the config error (no DB URL), which
  is deterministic.
- **Derive readiness inside `internal/api` (for example `NewRouter` sets `Ready` when `CollabStore` is
  non-nil).** This would also close the "ready with nil store" gap, but it moves a boot decision into the router
  and changes M1b's `ConnectRoutes` contract, which the issue assigns to `cmd/api`. Dropped.
- **A dedicated helm template entry or a new Secret value for the page client.** This adds chart surface for
  two variables that the existing `envFromSecret` mechanism already carries. Dropped: it is not needed for a dark
  release and is easier to add later.

## Platform impact

- Migrations: none run by default. `collab.NewStore` creates its schema only when `COLLAB_ENABLED=true`, which
  no environment sets.
- Backward compatibility: default behaviour is unchanged. The Connect host still answers 503, no new route is
  mounted, and the only rendered-manifest difference is two env entries with `"false"`.
- Resource impact: none while dark. When enabled, one more store shares the pgshared pool for its DSN.
- Risks and mitigations:
  - The ready-with-nil-store invariant is guarded in code and by `TestConnectBootStoreFailure`.
  - The secret could leak into plain env. The helm comment and a render test assert that no
    `COLLAB_UI_CLIENT_SECRET` value is rendered.
  - Silent skips could hide coverage. `COLLAB_E2E_REQUIRE_DB=1` makes them fail, and the PR records the counts.
  - Doc drift: append-only, with the first 77 lines checked by `git diff` in review.
