# Agent Connect M1d: trusted collaboration decide pages (slice of #1230)

## Context

Issue mctlhq/mctl-api#1238 is slice M1d of the Agent Connect M1 coordination issue #1230. It implements parent
task 5 of the parent specification (mctl-gitops `e3571ca5`, PR #3174,
`platform-gitops/agents-state/mctl-api/proposals/issue-1230-feat-agent-connect-m1-native-mcp-onboard/`, content
digest `sha256:055d11950112d4576cc8462b3968d3ed0b64d8e20b1e1e4b4be16b1063c948fb`): design.md section 3
"Trusted decide pages", the section 6 routing table for pages and callback, the requirements "Invitations" and
"Grants" EARS items that name the decide page, and the page-level parts of T2, T3, T4, T10, T13 and T17.

M1a (store, `internal/collab`), M1b (Connect host wrapper, `internal/api/connect_host.go`,
`auth.ConnectBaseURL`) and M1c (REST API, `internal/api/handlers_collab.go`, merged as mctl-api `b639ab56`) are in
place. M1c hands out `decide_url` links (`auth.ConnectBaseURL + "/collab/invitations/" + id` and
`".../collab/grants/" + id`) that today answer 404 because `ConnectRoutes.Pages` is nil. By design no bearer route
confirms an invitation, accepts one, or activates a grant: the REST `CollabStore` interface omits
`ConfirmInvitation`, `AcceptInvitation` and `ConfirmGrant`. M1d adds the only surface that makes those
transitions. It is a server-rendered page that requires a fresh interactive ZITADEL sign-in, which an agent cannot
perform. It copies the mechanics of `internal/api/deploy_approval_page.go`. It also adds the two read methods the
pages need (`GetInvitationFor` and `GetGrantFor` in `internal/collab`).

## User stories

- AS a project owner I WANT to confirm the invitation I asked my agent to send, after signing in myself, SO THAT
  no agent can enrol a collaborator without me.
- AS an invited recipient I WANT to see which project, owner tenant and expiry an invitation is for and accept
  or decline it after signing in, SO THAT I join only projects I chose.
- AS a project owner I WANT to see the grantee, operation, expiry and the current authority revision of a
  pending grant before activating it, SO THAT I activate exactly what I reviewed.
- AS a platform operator I WANT these pages to be dark unless Connect is ready, the UI flag is on and every
  option is present, and served only on `connect.mctl.ai`, SO THAT nothing changes for existing hosts and clients.

## Acceptance criteria (EARS)

Mounting and host binding (parent design.md section 6; T17)
- WHILE `Options.CollabPages` is nil or incomplete (`ProviderName`, `Issuer`, `ClientID`, `ClientSecret`,
  `Principals`, `Authz`, `Flow`, `Store` all required) THE SYSTEM SHALL leave `ConnectRoutes.Pages` unset, so
  `/collab/*` answers exactly as M1b answers today.
- WHILE the Connect host is not ready THE SYSTEM SHALL answer `/collab/*` on `connect.mctl.ai` with 503
  `connect_unavailable` (M1b wrapper, unchanged).
- WHILE Connect is ready and `ConnectRoutes.UIEnabled` is false THE SYSTEM SHALL answer `/collab/*` on the
  Connect host with 404 `not_found` (M1b wrapper, unchanged).
- WHEN a request for `/collab/*` arrives on any host other than the Connect host THE SYSTEM SHALL answer 404
  `not_found`, whatever the readiness and flags.
- WHEN the page builds the ZITADEL `redirect_uri` or any absolute link THE SYSTEM SHALL build it from
  `auth.ConnectBaseURL`, never from `Host`, `X-Forwarded-Host`, `X-Forwarded-Proto` or `Forwarded`.
- THE SYSTEM SHALL set the page cookie as `__Host-mctl_collab_page` (`Secure`, `HttpOnly`, `SameSite=Lax`,
  `Path=/`, no `Domain`), scoped to the Connect origin only.
- WHILE `TenantAuthzMode` is not `principal` THE SYSTEM SHALL refuse every page step with 503 and decide nothing,
  the same dark contract as `decideCollabCaller` step 1.

Page flow (parent design.md section 3)
- WHEN `GET /collab/invitations/{id}` or `GET /collab/grants/{id}` is requested THE SYSTEM SHALL read nothing,
  set no cookie, and render only a sign-in form that POSTs to `/collab/start`. A malformed id answers 400.
- WHEN `POST /collab/start` is received THE SYSTEM SHALL store a start entry in the shared flow store (kind
  `collab-page-start`, TTL 10 minutes, key = state + browser cookie) and redirect to ZITADEL with PKCE S256, a
  nonce, `prompt=login` and `max_age=0`.
- WHEN `GET /collab/callback` is received THE SYSTEM SHALL consume the start entry with `Flow.Take` and verify
  the ID token signature, audience, nonce and `auth_time` freshness. It SHALL resolve the signer with
  `auth.UserForSignIn` and require a human principal acting directly (`isGlovoOwnerCandidate`). It SHALL read the
  object with `GetInvitationFor` or `GetGrantFor` bound to that signer and render the fields together with only
  the decisions the signer may take.
- WHEN `POST /collab/confirm` is received THE SYSTEM SHALL consume the decide entry with `Flow.Take`, keyed by
  challenge, CSRF and browser cookie. It SHALL resolve the signer again, read the object again, and require the
  digest of the shown fields to equal the stored digest. Only then SHALL it call exactly one of
  `ConfirmInvitation`, `AcceptInvitation`, `DeclineInvitation` or `ConfirmGrant`, with the signer's own
  principal id.
- WHEN the signed-in inviter opens a `pending_owner` invitation THE SYSTEM SHALL offer only "confirm"
  (`pending_owner -> pending_recipient`).
- WHEN the signed-in recipient opens a `pending_recipient` invitation THE SYSTEM SHALL offer "accept" and
  "decline". For a `pending_owner` invitation it SHALL offer "decline" only.
- WHEN the signed-in project owner opens a `pending_owner` grant THE SYSTEM SHALL offer only "confirm".
- IF the decision posted is not in the set stored with the decide entry THEN THE SYSTEM SHALL refuse it with 400
  and decide nothing.

Refusals (T2, T3, T4, T10 at page level)
- IF the signer is not the bound signer (another principal, a platform admin, or a member who is not the owner),
  or the id is unknown, or the project is archived and the signer is not bound, THEN THE SYSTEM SHALL answer with
  one byte-identical "not found" page (status 404), leave state unchanged, and write a `denied` audit entry that
  carries the precise reason.
- IF the confirm is replayed (decide entry already taken) or the start entry is reused THEN THE SYSTEM SHALL
  refuse with 400 and decide nothing.
- IF the invitation or grant is past `expires_at`, or no longer in the expected state, at callback or confirm
  THEN THE SYSTEM SHALL show it as not decidable (callback) or refuse with 409 (confirm) and decide nothing.
- IF any shown field (state, expiry, project title, owner tenant, recipient or grantee, operation, authority
  revision, archived flag) changed between callback and confirm THEN THE SYSTEM SHALL refuse with 409 and decide
  nothing.
- IF `AcceptInvitation` returns `collab.ErrLimitMembers` THEN THE SYSTEM SHALL answer 409 with a page that names
  the member limit, and write a `failed` audit entry with refusal `collab_limit_members`.
- IF the flow store, the principal resolver or the collaboration store cannot answer THEN THE SYSTEM SHALL answer
  503 and decide nothing. An unreadable store is never read as "not found".
- THE SYSTEM SHALL NOT expose any bearer-authenticated route, MCP tool or REST handler that calls
  `ConfirmInvitation`, `AcceptInvitation` or `ConfirmGrant`. `CollabStore` in `interfaces.go` stays without them.
- THE SYSTEM SHALL audit every page decision and refusal through `auditCollab` with operations
  `page.invitation.confirm`, `page.invitation.accept`, `page.invitation.decline`, `page.grant.confirm` and
  `page.signin`, with ids only and no display names or tokens.

Store reads (owned by this slice, frozen for other slices)
- WHEN `GetInvitationFor(ctx, id, signer)` is called by the inviter or the recipient THE SYSTEM SHALL return the
  invitation with its project's title, owner principal, owner tenant, authority revision and archived flag.
- WHEN `GetGrantFor(ctx, id, signer)` is called by the project owner THE SYSTEM SHALL return the grant with the
  same project fields.
- IF the caller of either read is not bound THEN THE SYSTEM SHALL return `collab.ErrWrongSigner`, checked before
  `collab.ErrArchived`. For an unknown or malformed id it SHALL return `collab.ErrNotFound`. The page maps both
  to the same answer.

Rate limiting
- WHILE serving `/collab/*` THE SYSTEM SHALL apply only the Connect router's existing per-trusted-IP limit (120 per
  minute, `connect_host.go`). There is no per-user limit because no identity exists before sign-in, and each step
  is bounded by the one-time flow store entries.

## Out of scope

- DNS, ingress, TLS, deployment, the ZITADEL redirect URI registration for `https://connect.mctl.ai/collab/callback`,
  and switching on `COLLAB_UI_ENABLED` or Connect readiness in any environment.
- `cmd/api` wiring (reading `COLLAB_UI_ENABLED` and the `COLLAB_PAGE_*` settings into `Options.CollabPages` and
  `ConnectRoutes.UIEnabled`), helm, `openapi.yaml`, `docs/collaboration.md`, and `internal/api/interfaces.go`.
  These belong to M1e.
- MCP tools (M1e), M2 (#1231), M3 (#1232).
- Any change to existing `Options` fields other than adding `CollabPages`, to existing OAuth scopes, tenant
  membership, portal mapping or main-host MCP tools.
- A grant "reject" on the page. The owner revokes through the existing `DELETE /api/v1/collab/grants/{id}`.
- The coverage matrix of T1-T17 (M1e).

## Open questions

1. Parent requirements ("Invitations") say a non-bound signer is refused with `collab_wrong_recipient`. The frozen
   contract in #1238 says wrong signer, archived and unknown id must be indistinguishable. This proposal renders
   one 404 page for all three. The code `collab_wrong_recipient` (or `collab_not_owner` for grants) appears only
   as the audit `RefusalCode`. The reviewer should confirm.
2. `collab.Store.ConfirmGrant` refuses a non-owner with `ErrNotOwner`, not `ErrWrongSigner`, and checks it before
   `ErrArchived`. The page reads through `GetGrantFor` first, which returns `ErrWrongSigner` for a non-owner, and
   it maps `ErrNotOwner` from `ConfirmGrant` to the same indistinguishable page. `ConfirmGrant` itself is not
   changed (M1a contract).
3. The parent design shows the recipient's "display name" on the invitation page. The store holds principal ids
   only, and resolving another principal's display name is not available to the page without a new resolver
   method. This proposal shows the recipient principal id, plus the signer's own display name from the ID token.
   A follow-up can add the recipient display name.
4. The issue says "using the M1c path constants", but M1c builds `decide_url` with inline string literals in
   `handlers_collab.go` (`requestInvitation`, `requestGrant`). M1d defines the page path constants in its own file
   and adds a test asserting that the REST `decide_url` prefixes equal them, without editing `handlers_collab.go`.
5. `COLLAB_UI_ENABLED=true` is honoured through `ConnectRoutes.UIEnabled`, which M1b already gates on. No code in
   `cmd/api` sets it today, and setting it is M1e's wiring. Until M1e lands, the pages are mountable only in tests.
6. Between the confirm's re-read and the store transition there is a short window in which a rename (title) or a
   revision bump could slip through: the store CAS guards state, signer and expiry, but not title or revision.
   This is accepted for M1. Closing it fully needs an expected-revision argument on the M1a write methods, which
   is out of this slice's frozen scope.
7. The deployed configuration of mctl-api could not be observed (see design.md "Deployed state checked"). The
   ZITADEL web client and its redirect URI for the Connect host are a dark-release prerequisite, not an M1d task.
