# Agent Connect M1e2: wiring, readiness, helm, docs and final integration

## Context

Issue mctlhq/mctl-api#1245 is the last slice (M1e2) of the Agent Connect M1 epic (mctl-api#1230). The earlier
slices are merged. M1a added the store (`internal/collab`), M1b the dark Connect endpoint (`cmd/api/connect.go`,
`internal/api/connect_host.go`), M1c the REST handlers (`internal/api/handlers_collab.go`), M1d the decide pages
(`internal/api/collab_decide_page.go`) and M1e1 the eleven Connect MCP tools (`internal/mcp/collab.go`, merged
in `f9c9420`). Nothing in `cmd/api` connects these parts yet. `configureConnect` hard-codes `const ready = false`.
`main.go` never sets `api.Options.CollabStore` or `api.Options.CollabPages`, so the router mounts no collaboration
REST handler and no decide page. Helm has no `COLLAB_*` key.

This slice owns that wiring. It derives readiness from `COLLAB_ENABLED` and `TENANT_AUTHZ_MODE`, builds the store,
and sets the env contract (`COLLAB_*`, `COLLAB_UI_CLIENT_ID`, `COLLAB_UI_CLIENT_SECRET`) and its secret delivery
path. It also adds helm defaults with the updated golden file, the append-only documentation in
`docs/collaboration.md`, a pilot record template, a boot-level integration test and the T1-T17 coverage matrix.
Everything stays dark by default. This slice does not activate Connect in any environment.

## User stories

- AS a platform operator I WANT Connect readiness derived from explicit flags and a healthy store SO THAT
  `connect.mctl.ai` serves only a fully wired collaboration surface, and otherwise answers 503.
- AS a platform operator I WANT the helm chart to ship `COLLAB_ENABLED` and `COLLAB_UI_ENABLED` defaulted to
  `"false"` SO THAT upgrading the chart changes nothing until a separate activation decision.
- AS a reviewer I WANT a boot-level test that builds the router the way `main.go` does, plus a T1-T17 coverage
  matrix keyed by Go test names SO THAT I can check the M1 acceptance tests against code instead of claims.
- AS a future pilot user I WANT documentation and a pilot record template SO THAT a later, separately approved
  pilot can be run and recorded the same way each time.

## Acceptance criteria (EARS)

- WHILE `COLLAB_ENABLED` is not exactly `true` THE SYSTEM SHALL set `ConnectRoutes.Ready` and
  `OAuthServer.ConnectReady` to false, SHALL NOT construct the collaboration store, and SHALL answer every
  request whose Host is `connect.mctl.ai` with 503 `connect_unavailable`.
- WHILE `TENANT_AUTHZ_MODE` is not `principal` THE SYSTEM SHALL keep Connect not ready, even when
  `COLLAB_ENABLED=true`, and SHALL log one line naming the reason.
- WHEN `COLLAB_ENABLED=true`, `TENANT_AUTHZ_MODE=principal`, the principal store is available and the
  collaboration store is built THE SYSTEM SHALL set Connect ready, set `api.Options.CollabStore` to that store,
  and serve `/api/v1/collab/*` and `/mcp` (the eleven M1e1 tools) on the Connect host.
- IF `COLLAB_ENABLED=true` and no collaboration database URL resolves (`COLLAB_DB_URL`, else `AUDIT_DB_URL`)
  THEN THE SYSTEM SHALL refuse to start, with an `invalid configuration` log line naming the missing variable.
- IF `COLLAB_ENABLED=true` and building the collaboration store fails THEN THE SYSTEM SHALL record the failure
  through `initStore` (so `/readyz` reports the pod not ready), keep Connect not ready, and log the reason. It
  SHALL never produce a host that reports Connect ready while the collaboration handler is nil.
- IF Connect would be ready but `api.Options.CollabStore` is nil THEN `configureConnect` SHALL return an error
  and startup SHALL fail (invariant guard).
- WHEN Connect is ready and `COLLAB_UI_ENABLED=true` and every `CollabPagesOptions` field is present (issuer,
  provider name, `COLLAB_UI_CLIENT_ID`, `COLLAB_UI_CLIENT_SECRET`, principal resolver, `PrincipalAuthz`, flow
  store, collaboration store) THE SYSTEM SHALL set `api.Options.CollabPages` so the decide pages are mounted.
- IF `COLLAB_UI_ENABLED=true` and any page dependency is missing THEN THE SYSTEM SHALL leave
  `api.Options.CollabPages` nil and log one line that lists each missing item by name, as
  `deployApprovalOptions` does. The Connect host then answers 404 on `/collab/*`.
- WHILE `COLLAB_UI_ENABLED` is not `true` THE SYSTEM SHALL leave `api.Options.CollabPages` nil.
- WHEN the helm chart is rendered with default values THE SYSTEM SHALL emit `COLLAB_ENABLED: "false"` and
  `COLLAB_UI_ENABLED: "false"`, emit no page client secret value, and match the updated
  `helm/testdata/default-deployment.golden.yaml`.
- WHEN the boot-level test builds the router as `main.go` does, with Connect enabled against
  `TEST_DATABASE_URL`, THE SYSTEM SHALL complete a Connect MCP tool call that reaches the collaboration REST
  handler over the loopback and returns the store's data.
- IF `TEST_DATABASE_URL` is unset during the end-to-end run (`COLLAB_E2E_REQUIRE_DB=1`) THEN the
  Postgres-backed collaboration tests SHALL fail instead of skipping.
- WHEN this slice is merged THE SYSTEM SHALL have `docs/collaboration.md` with its first 77 lines byte-identical
  and new sections appended for the env contract, readiness, tool and scope matrix, client connection, onboarding
  steps and the T1-T17 coverage matrix. In the matrix, T10 cites M1c, M1d and M1e1 tests and debt #1242 is listed
  as "not covered".

## Out of scope

- DNS, TLS, ingress, the `connect.mctl.ai` host on any ingress, and deployment.
- Enabling `COLLAB_ENABLED` or `COLLAB_UI_ENABLED` in any environment, and creating the ZITADEL web client or the
  ExternalSecret in mctl-gitops.
- The dark-release plan (a separate deliverable).
- M2 and M3, and the debt in #1242.
- Changing any behaviour of the M1a-M1e1 code paths beyond setting their wiring options.

## Open questions

- Store failure policy: the issue allows either "startup fails" or "Ready is false with a logged reason". This
  proposal picks the second, using the existing `initStore`/`StoreInitFailures` path, which also takes the pod
  out of `/readyz`. A missing database URL is a configuration error and does fail startup. The reviewer should
  confirm this choice.
- Database URL variable: this proposal introduces `COLLAB_DB_URL` with an `AUDIT_DB_URL` fallback, following
  `SURFACE_IDENTITY_DB_URL`. The parent spec only says "the shared pool". It needs confirmation that the deployed
  `AUDIT_DB_URL` database is the intended home for the `collab_*` tables.
- Deployed configuration: mctl-api's deployed values are not in the gitops checkout available to this run
  (`services/admins/mctl-api` does not exist). `mctl_get_service_config admins/mctl-api` returned "service not
  found". This run did not confirm the current `TENANT_AUTHZ_MODE`, the database URLs or the secret names in
  production. That gap does not block this slice because it activates nothing.
- Status HOLD: the issue says the slice waits for M1d (#1238) and M1e1 (#1239). Both are present on `main`
  (`internal/api/collab_decide_page.go`; merge `f9c9420` of #1248), so the hold condition appears to be met.
  Approval is still separate and digest-bound.
