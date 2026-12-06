# Agent Connect M1e1: the eleven collaboration MCP tools in the Connect registry, with autonomous tests

## Context

Issue mctlhq/mctl-api#1239 is slice M1e1 of the Agent Connect M1 coordination issue #1230 (epic
mctlhq/.github#453). The authoritative parent specification is the M1 proposal in `mctlhq/mctl-gitops` at merge
commit `e3571ca5` (PR #3174), directory
`platform-gitops/agents-state/mctl-api/proposals/issue-1230-feat-agent-connect-m1-native-mcp-onboard/`, content
digest `sha256:055d11950112d4576cc8462b3968d3ed0b64d8e20b1e1e4b4be16b1063c948fb`. This slice implements parent
task 6 (design section 4 "MCP tools (`internal/mcp/collab.go`)" and the "Tool to REST loopback" bullet of design
section 6) and the M1e1 contract written into the issue on 2026-12-03. Parent tasks 7, 8 and 9 (wiring,
readiness, helm, `docs/collaboration.md`, pilot template) and end-to-end T1 moved to M1e2 (#1245) and are not part
of this proposal.

The merged M1b slice built an isolated, still empty Connect MCP registry (`internal/mcp/connect.go`
`NewConnectMCPServer`) and a loopback helper (`connectRequest`); the merged M1c slice (mctl-api `b639ab56`) built
the collaboration REST API (`internal/api/handlers_collab.go`, 14 routes under `/api/v1/collab`). M1e1 fills the
Connect registry with exactly eleven thin tools that call those REST routes back over loopback with the caller's
own Connect bearer, hardens the loopback helper, and proves with autonomous tests (against the real merged
`api.NewRouter` and a fake `api.CollabStore`) that the tools work, that none of them can decide anything, and that
the main registry is untouched. Production stays dark: `cmd/api/connect.go` keeps `const ready = false` until M1e2.

## User stories

- AS a project owner using Claude Code or Codex against the Connect endpoint I WANT to create a project and
  request an invitation or a grant from my MCP client SO THAT I only have to open the returned decide page to
  confirm it.
- AS a collaborator I WANT read-only tools that show my own identity, projects, invitations, grants and access
  decision SO THAT I can verify what I can and cannot do.
- AS a collaborator or owner I WANT to leave a project or revoke a grant from my MCP client SO THAT de-escalation
  never needs a page.
- AS the platform owner I WANT the tools to be unable to confirm, accept or activate anything, and to reach the
  REST API only as the caller SO THAT an AI client holding a bearer token cannot escalate.
- AS a reviewer I WANT each security property of the loopback helper pinned by a test that a mutation breaks SO
  THAT a later refactor cannot silently weaken it.

## Acceptance criteria (EARS)

Registry

- THE SYSTEM SHALL register in `NewConnectMCPServer` (`internal/mcp/connect.go`), directly and not through the
  `connectExtraTools` test hook, exactly these eleven tools and no other: `mctl_list_collab_projects`,
  `mctl_get_collab_project`, `mctl_list_collab_invitations`, `mctl_list_collab_grants`,
  `mctl_check_collab_access`, `mctl_get_collab_identity`, `mctl_create_collab_project`,
  `mctl_request_collab_invitation`, `mctl_request_collab_grant`, `mctl_revoke_collab_grant`,
  `mctl_leave_collab_project`.
- THE SYSTEM SHALL NOT register any of the eleven tools in the main registry (`NewMCPServer`), SHALL NOT change
  `TestNewMCPServer_ToolCount`, and SHALL NOT add any of them to `docs/portal-allowlist.json`.
- THE SYSTEM SHALL build the eleven tools from one fixed, package-level route table (tool name, HTTP method, REST
  path template, class read / request / de-escalate), so tests can walk every route a tool can reach.
- THE SYSTEM SHALL keep the existing Connect audience middleware (`connectAudienceMiddleware`) outermost on every
  one of the eleven tools.

Loopback helper

- WHEN a Connect tool calls the REST API THE SYSTEM SHALL send the request to the fixed loopback `apiURL` of the
  `Server`, with `req.Host = auth.ConnectHost`, never resolving public DNS and never reading an inbound Host or
  `X-Forwarded-*` header.
- WHEN a Connect tool calls the REST API THE SYSTEM SHALL send as bearer only `auth.TokenFromContext(ctx)`.
- IF `auth.TokenFromContext(ctx)` is empty THEN THE SYSTEM SHALL return an error without sending any request and
  SHALL NOT fall back to the server's `apiToken`.
- WHEN the helper is given a body THE SYSTEM SHALL send it JSON-encoded with `Content-Type: application/json`.
- IF the REST API answers with a redirect THEN THE SYSTEM SHALL NOT follow it and SHALL treat the response as an
  error.
- IF the REST API answers with a non-2xx status THEN THE SYSTEM SHALL return an error whose text is
  `<code>: <message>` taken from the REST error body, and a fixed fallback form when the body has no code.
- THE SYSTEM SHALL keep the signature of the existing `connectRequest(ctx, method, path)` so the M1b isolation
  test still compiles.

Tool arguments and results

- WHEN `mctl_request_collab_invitation` or `mctl_request_collab_grant` is called THE SYSTEM SHALL require
  `expires_at` (RFC 3339) and `idempotency_key` and pass both through unchanged to the REST body.
- IF a required argument is missing, of the wrong type, or an id does not match its expected shape (`cprj_`,
  `cgr_`, `prn_` plus 26 Crockford base32 characters) THEN THE SYSTEM SHALL return a tool error and SHALL NOT make
  any REST call.
- WHEN a tool places an id in a REST path THE SYSTEM SHALL validate it first and then `url.PathEscape` it.
- WHEN `mctl_leave_collab_project` is called THE SYSTEM SHALL accept only `project_id` and SHALL take the member
  from `auth.UserFromContext(ctx).PrincipalID()`; IF that is empty THEN THE SYSTEM SHALL refuse without a REST
  call.
- THE SYSTEM SHALL NOT send `owner_principal` or `owner_tenant` in any REST body or query.
- WHEN a REST call succeeds THE SYSTEM SHALL return the REST body unchanged as the tool result text.
- WHEN a REST response contains a `decide_url` THE SYSTEM SHALL return it only if it starts with
  `auth.ConnectBaseURL + "/collab/"`; IF it does not THEN THE SYSTEM SHALL return a tool error and no URL. No tool
  SHALL build a decide URL itself.
- THE SYSTEM SHALL NOT expose any tool that confirms, accepts or declines an invitation or activates a grant, and
  no tool SHALL reach a `/collab/` page route or any confirm, accept or decline route.

Dark invariant

- WHILE `cmd/api/connect.go` keeps `const ready = false` THE SYSTEM SHALL answer every Connect-host `/mcp`
  request 503 `connect_unavailable`, even though the production Connect registry now holds eleven tools.
- IF the Connect registry is reachable (Connect ready) while `ConnectRoutes.Collab` is nil and no `CollabStore` is
  set THEN every one of the eleven tools SHALL return a tool error and none SHALL report success; a test SHALL fail
  if any tool reports success in that configuration.

## Out of scope

- `cmd/api` (including `cmd/api/connect.go` and its `const ready = false`), `helm/`, the helm golden file, env
  wiring of `COLLAB_ENABLED` / `COLLAB_UI_ENABLED` / `COLLAB_UI_CLIENT_ID` / `COLLAB_UI_CLIENT_SECRET`, readiness
  derivation, startup collision refusal and the dark-state log line (M1e2, #1245).
- `docs/collaboration.md` (append-only, owned by M1e2), the pilot record template, the T1-T17 coverage matrix and
  the final T13 mutation run appended to docs (M1e2).
- End-to-end T1 through the decide pages (M1e2; pages are M1d, #1238).
- Any change to `internal/mcp/server.go`, `TestNewMCPServer_ToolCount`, `docs/portal-allowlist.json`,
  `internal/auth`, `internal/collab`, `internal/api/connect_host.go`, or `internal/api/handlers_collab.go`.
- REST routes without a tool: `PATCH /projects/{id}` (rename/archive), `DELETE /invitations/{id}`,
  `POST /invitations/{id}/decline`, and removal of another member by the owner.
- DNS, ingress, TLS, deployment, activation of any flag in any environment, live client setup, M2 (#1231), M3
  (#1232).

## Open questions

- `mctl_create_collab_project`: the issue's rule "`expires_at` and `idempotency_key` required and passed through"
  cannot apply to it, because the merged `createProject` handler accepts only `tenant` and `title`. This proposal
  applies the rule to the invitation and grant request tools only and creates projects with `tenant` and `title`.
  A retried create can therefore create a second project (bounded by the 10-project cap from T15). Adding an
  idempotency key would be an M1c/M1a REST change and is not made here.
- Parent design section 4 says request tools "state that the person must open it and that the tool cannot
  decide", while the M1e1 contract says "REST bodies returned unchanged". This proposal returns the REST body
  unchanged as the first text content and states the must-open/cannot-decide rule in the tool description only.
  If the reviewer wants a second, fixed text content block in the result, it is a one-line change.
- Contract point 5, "a test must fail if the registry is reachable while `Collab` is nil", is read as: with
  Connect ready, the Connect MCP handler mounted and no collab handler, every tool must fail closed (error, no
  success), and with `Ready: false` every Connect `/mcp` call is 503. A guard that refuses `Ready: true` with nil
  `Collab` at construction belongs in `connect_host.go` or `cmd/api` (both off limits here) and is left to M1e2.
- Id shape checks duplicate the unexported regular expressions in `internal/collab/ids.go`, because
  `internal/collab` must not be touched. A later slice may export them; the duplication is pinned by a test that
  round-trips ids the fake store generates in the real shape.
- Changing `connectRequest` to delegate to the new helper removes its current fallback to `apiToken`
  (`effectiveToken`). That is the intended hardening and only the M1b isolation test calls it, but the reviewer
  should confirm no other caller is expected.
- Deployed state: the mctl-api service's deployed values could not be observed (see design.md "Deployed state
  checked"). This slice changes no deployed configuration, so the gap does not block it.
