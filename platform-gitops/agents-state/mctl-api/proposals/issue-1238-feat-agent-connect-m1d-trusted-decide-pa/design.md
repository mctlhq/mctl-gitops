# Design: issue-1238-feat-agent-connect-m1d-trusted-decide-pa

## Current state

Read at mctl-api `b639ab5` (merge of M1c, PR #1246).

- `internal/api/connect_host.go` (M1b): `ConnectRoutes{Ready, UIEnabled, MCP, Collab, Pages}`. `withConnectHost`
  sends the reserved host to `connectRouter()`, answers 503 `connect_unavailable` while not ready, answers 400
  `connect_host_invalid` for a malformed reserved host, and answers 404 for `isCollabPath` on every other host.
  `connectRouter()` mounts `/collab` and `/collab/*` to `c.Pages` only `if c.UIEnabled && c.Pages != nil`,
  outside the bearer group. It applies `skipLoopbackRateLimit(httprate.Limit(120, time.Minute, keyByTrustedIP))`
  and `securityHeaders()` to everything.
- `internal/auth/connect.go` (M1b): constants `ConnectHost = "connect.mctl.ai"`,
  `ConnectBaseURL = "https://connect.mctl.ai"`, and `NormalizeConnectHost`.
- `internal/api/handlers_collab.go` (M1c): REST routes only. `requestInvitation` sets
  `DecideURL = auth.ConnectBaseURL + "/collab/invitations/" + inv.ID` and `requestGrant` sets
  `".../collab/grants/" + g.ID` (inline literals, no exported constants). Helpers reused by M1d:
  `auditCollab(r, user, op, status, collabAuditFields)` (operation `collab.<op>`), `collabErrorCode`, and
  `decideCollabCaller`, whose step 1 refuses unless `TenantAuthzMode == TenantAuthzPrincipal`.
- `internal/api/interfaces.go`: `CollabStore` deliberately omits `ConfirmInvitation`, `AcceptInvitation` and
  `ConfirmGrant` ("belong to the decide pages ... no REST route can confirm or accept").
- `internal/api/router.go`: `Options.Connect`, `Options.CollabStore`. `NewRouter` copies `*opts.Connect` and fills
  `Collab` when it is nil and `CollabStore` is set (lines ~517-523). This is the pattern M1d mirrors for `Pages`.
- `internal/api/deploy_approval_page.go`: the reference mechanics. `DeployApprovalPageOptions` plus `enabled()`;
  `__Host-` cookie; start, callback and confirm paths; flow kinds; `put`/`take` over `flowstore.Store` (`Take` is
  atomic); `lazyOIDCProvider`; PKCE S256, nonce, `prompt=login`, `max_age=0`; `auth_time` freshness check;
  `basketIdentity`; `auth.UserForSignIn`; `isGlovoOwnerCandidate`; a decide entry carrying the shown
  `decisionBinding`; a re-read and binding compare at confirm; CSP with `form-action 'self' https://<issuer host>`;
  `renderShellPage`/`shellPage` from `page_shell.go`. Its `redirect_uri` is `opts.BaseURL + deployCallbackPath`.
  M1d replaces that with the `auth.ConnectBaseURL` constant.
- `internal/collab/invitations.go` (M1a): `ConfirmInvitation` (signer must be the inviter, `pending_owner ->
  pending_recipient`), `AcceptInvitation` (recipient, `pending_recipient -> accepted` plus membership, returns
  `ErrAlreadyMember` or `ErrLimitMembers`, rolled back), and `DeclineInvitation` (recipient, either pending
  state). `refuseInvitation` and `archivedRefusal` return `ErrWrongSigner` before state or `ErrArchived`.
- `internal/collab/grants.go`: `ConfirmGrant` returns `ErrNotOwner` for a non-owner before `ErrArchived`, then
  CAS on `pending_owner` and expiry, then requires the grantee to still be a member (`ErrNotMember`).
- `internal/collab/projects.go`: `GetProjectFor` returns the project only to the owner or an active member. A
  recipient who is not yet a member cannot read the project title or tenant. There is no get-by-id for
  invitations or grants (`ListInvitationsFor`, `ListGrantsFor` only). Id regexes (`invRe`, `grantRe`) are
  unexported in `internal/collab/ids.go`.
- `internal/auth/signin_user.go`: `UserForSignIn` resolves a federated human identity exactly as a bearer would.
- Tests: `deploy_approval_page_test.go` builds on `newBasketEnv` (`glovo_basket_approval_page_test.go`), which
  runs a fake ZITADEL (`b.idp`: authorize and token endpoints, signer key, `extra` claims) and an in-memory flow
  store. `handlers_collab_pg_test.go` runs against `TEST_DATABASE_URL` (`newPGCollab`), and
  `handlers_collab_test.go` has `fakeCollab`, which records writes.

Deployed state checked:
- `mctl_get_service_config(team=admins, service=mctl-api)`: error "service not found: admins/mctl-api". Not
  observed.
- `$MCTL_GITOPS_ROOT/services/*/mctl-api`: no such directory in the checkout. A grep for `COLLAB_UI` and
  `connect.mctl.ai` under `services/` and `tenants/` found nothing. Not observed is not the same as absent: where
  mctl-api is deployed from, and whether any Connect or collab flag is set, is unknown (Open question 7).
- Parent spec read from `platform-gitops/agents-state/mctl-api/proposals/issue-1230-feat-agent-connect-m1-native-mcp-onboard/`
  in the local gitops checkout (design.md section 3 and section 6, requirements "Invitations" and "Grants",
  tasks 5, T2-T4, T10, T13, T17). The M1c proposal (`issue-1237-...`) was also read: its design says
  `decide_url` "answers 404 until M1d mounts Pages" and that `ErrLimitMembers` is "reachable only at accept, M1d".

## Proposed solution

### Files

1. **`internal/collab/reads.go` (new)**. These are the additive reads owned by M1d.
   ```go
   type ProjectFacts struct { ID, Title, OwnerPrincipal, OwnerTenant string; AuthorityRevision int64; Archived bool }
   type InvitationDetail struct { Invitation; Project ProjectFacts }
   type GrantDetail      struct { Grant;      Project ProjectFacts }
   func (s *Store) GetInvitationFor(ctx context.Context, id, signer string) (InvitationDetail, error)
   func (s *Store) GetGrantFor(ctx context.Context, id, signer string) (GrantDetail, error)
   ```
   Each is one read-only `SELECT` joining `collab_invitations` (or `collab_grants`) with `collab_projects`, with
   lazy expiry applied through `scanInvitation` or `scanGrant`. Order of checks:
   malformed id or signer, then `ErrNotFound`; no row, then `ErrNotFound`; signer not bound (inviter or recipient
   for invitations, `owner_principal` for grants), then `ErrWrongSigner`; otherwise the record with
   `Archived = archived_at IS NOT NULL`. Archived is reported to a bound signer only as data, never as an error
   ahead of `ErrWrongSigner`. A database error is wrapped (`fmt.Errorf("collab: get invitation: %w", err)`) and is
   never one of the typed errors.

2. **`internal/api/collab_decide_page.go` (new)**. This is the page itself, the same package as M1c, with no
   colliding names (prefix `collabPage...`).
   - `type CollabPagesOptions struct { ProviderName, Issuer, ClientID, ClientSecret string; Principals auth.PrincipalResolver; Authz *auth.PrincipalAuthz; Flow flowstore.Store; Store CollabPageStore; clock func() time.Time }`
     with `enabled()` requiring every field. There is no `BaseURL`.
   - `type CollabPageStore interface { GetInvitationFor; GetGrantFor; ConfirmInvitation; AcceptInvitation; DeclineInvitation; ConfirmGrant }`,
     with `var _ CollabPageStore = (*collab.Store)(nil)` in this file, not in `interfaces.go`.
   - Constants: `collabPageCookie = "__Host-mctl_collab_page"`, `collabInvitationPagePrefix = "/collab/invitations/"`,
     `collabGrantPagePrefix = "/collab/grants/"`, `collabStartPath = "/collab/start"`,
     `collabCallbackPath = "/collab/callback"`, `collabConfirmPath = "/collab/confirm"`, `collabChallengeTTL = 10m`,
     and flow kinds `collab-page-start` and `collab-page-decide`, distinct from every other page.
   - `collabDecider{opts, lazyOIDCProvider, now}` with `put`/`take` (copied from `deployDecider`) and
     `oauthConfig` whose `RedirectURL` is `auth.ConnectBaseURL + collabCallbackPath`.
   - `func (h *Handlers) collabPageRoutes() http.Handler`: a chi router with
     `GET /collab/invitations/{id}`, `GET /collab/grants/{id}`, `POST /collab/start`, `GET /collab/callback`,
     `POST /collab/confirm`, and 404 for anything else.
   - Step handlers mirror the deploy page one-for-one:
     - **link page** (GET): validate the id against a page-local regex equal to `collab/ids.go`, then render the
       sign-in form (hidden `kind` in {`invitation`,`grant`} and `id`). It reads no store and sets no cookie.
     - **start** (POST, 4 KiB body): random browser, state and nonce, a PKCE verifier, `Flow.Put` the start entry
       `{Kind, ID, StartedAt, Nonce, Verifier}` under `basketStartKey(state, browser)`, set the cookie, and 303 to
       ZITADEL with `prompt=login` and `max_age=0`.
     - **callback**: `Flow.Take` the start entry, then exchange the code, verify the ID token, nonce and
       `auth_time >= StartedAt - 1m`. Build `basketIdentity`, then `auth.UserForSignIn`, then
       `isGlovoOwnerCandidate`. Then `GetInvitationFor`/`GetGrantFor(ctx, id, user.PrincipalID())`, then compute
       `allowed` decisions from (role, effective state, expiry, archived). If none are allowed, render "nothing to
       decide". Otherwise `Flow.Put` the decide entry
       `{Kind, ID, StartedAt, Identity, Allowed []string, ShownDigest string}` under
       `basketDecideKey(challenge, csrf, browser)` for the remaining TTL, and render the fields and buttons.
     - **confirm** (POST, 4 KiB): `Flow.Take` the decide entry, clear the cookie, require `decision` to be in
       `Allowed`, run `UserForSignIn` again, re-read, recompute the digest, and compare it with `ShownDigest`
       (`subtle.ConstantTimeCompare`). Then call exactly one store write with `user.PrincipalID()` and map the
       result.
   - **Shown-field digest**: `collabShownDigest` = `"sha256:" + hex(sha256(canonical JSON))` of
     `{kind, id, state(effective), expires_at(RFC3339Nano UTC), project_id, project_title, owner_principal, owner_tenant, authority_revision, archived, inviter, recipient | grantee, operation}`.
     These are exactly the values rendered on the page, so a change to anything the person saw refuses the
     confirm. This is the same role `decisionBinding` plays in `approval_binding.go`. The page does not reuse
     that struct because there is no `aar_` grant here.
   - **Signer binding**: the store call receives only the principal resolved from the fresh sign-in.
     `auth.UserFromContext` (bearer) is never read on these routes, and an `Authorization` header is ignored, not
     honoured.
   - **Indistinguishable refusal**: `collab.ErrNotFound`, `ErrWrongSigner`, `ErrNotOwner`, a non-candidate user
     and a `UserForSignIn` refusal all render `collabPageNotFound()`: status 404, one fixed title and message, no
     id echoed. The page bytes are identical. The audit records the real reason (`collab_wrong_recipient`,
     `collab_not_owner`, `collab_invitation_not_found`, `sign-in refused`). A bound signer on an archived project
     sees "This project is archived" (409), matching the store's rule that only the bound signer learns it.
   - **Error mapping at confirm**: `ErrStateConflict` and `ErrExpired` give 409 "already decided or expired";
     `ErrLimitMembers` gives 409 "the project already has the maximum number of members", audited `failed` with
     refusal `collab_limit_members`; `ErrAlreadyMember` and `ErrNotMember` give 409 with their codes; any other
     error gives 503 "nothing was decided" (`collabErrorCode` supplies the code for the audit).
   - **Dark contract**: every step first checks `h.opts.TenantAuthzMode == TenantAuthzPrincipal`, else 503.
   - **Audit**: `h.auditCollab(r, user, "page.<kind>.<decision>" | "page.signin", status, collabAuditFields{ProjectID, InvitationID|GrantID, OwnerPrincipal, RecipientPrincipal, Refusal, Extra{"surface":"collab-decide-page","provider","subject"}})`.
     The statuses are `denied`, `failed`, `succeeded` and `error`.
   - **CSP**: `default-src 'none'; style-src 'unsafe-inline'; form-action 'self' https://<issuer host>; frame-ancestors 'none'; base-uri 'none'`.
     There is no script.

3. **`internal/api/router.go` (one field and one mount block)**.
   - Add `CollabPages *CollabPagesOptions` to `Options`.
   - In `NewRouter`, next to the `Collab` fill-in:
     `if opts.Connect != nil && opts.Connect.Pages == nil && opts.CollabPages.enabled() { c := *opts.Connect; c.Pages = h.collabPageRoutes(); opts.Connect = &c; h.opts = opts }`.
     The decider is built inside `collabPageRoutes`. `UIEnabled` and `Ready` remain the M1b wrapper's gate, so the
     routing table is enforced in one place.

### Why the page calls the store directly

Issue item 1 (2026-12-03 correction) says no REST route confirms or accepts, and the store is the only place that
holds the CAS. Routing the page through a REST handler would need a bearer, which is exactly what must not be able
to confirm. The page holds the store (`CollabPageStore`), and the signer is the fresh sign-in principal.

### Routing table realised (parent design.md section 6)

| Host / state | `/collab/*` and callback |
|---|---|
| main host, unknown host | 404 `not_found` (M1b `isCollabPath`) |
| `connect.mctl.ai`, not ready | 503 `connect_unavailable` (M1b) |
| `connect.mctl.ai:8443`, `connect.mctl.ai.` | 400 `connect_host_invalid` (M1b) |
| Connect ready, `UIEnabled=false` or options incomplete | 404 `not_found` (connectRouter NotFound) |
| Connect ready, `UIEnabled=true`, options complete | page handlers |

## Alternatives

1. **Generalise `deployDecider` into a shared page engine** used by the deploy, release and collab pages. This
   would mean less code, but it touches four security-critical pages that are already reviewed and widens the
   slice beyond "do not redesign M1". It was rejected; the copy is local and named `collabPage...`.
2. **Confirm through a REST route that requires a "fresh sign-in" claim on the bearer.** Any agent holding the
   person's token could replay it, and it contradicts the parent's "no bearer route can confirm" and T10. It was
   rejected.
3. **Show data from `ListInvitationsFor`/`ListGrantsFor` plus `GetProjectFor`** instead of new reads. The
   recipient is not yet a member, so `GetProjectFor` returns `ErrNotFound` and the title and owner tenant cannot be
   shown. The list scan is O(n) and would leak the ordering of errors. It was rejected in favour of the bound
   single-row reads that the issue freezes (item 4).

## Platform impact

- **Migrations**: none. The reads are `SELECT`s on existing M1a tables.
- **Backward compatibility**: dark by default. `Options.CollabPages` is nil everywhere (`cmd/api` is not touched),
  so `ConnectRoutes.Pages` stays nil and every host answers as today. No existing route, scope, MCP tool or
  `Options` field changes. `CollabStore` in `interfaces.go` is unchanged, so REST still cannot confirm.
- **Resource impact**: two flow store entries per decision (10-minute TTL) and two single-row selects per page
  view. This is negligible.
- **Risks and mitigations**:
  - *Host spoofing or open redirect*: `redirect_uri` and every link use `auth.ConnectBaseURL`; T17 sends forged
    `Host` and `X-Forwarded-Host` values. The cookie is `__Host-` without `Domain`.
  - *Replay*: atomic `Flow.Take` on both entries, and the store CAS on state. Covered by T2 and the mutation check.
  - *Signer confusion (admin or another member)*: the store calls take only the sign-in principal. The bound read
    returns `ErrWrongSigner` first. Covered by T4 and T10.
  - *Oracle on ids or archived state*: one byte-identical 404 page. Covered by a bytes-equal test.
  - *Shown/decided drift*: digest binding, with a residual store-level window (Open question 6).
  - *Unreachable ZITADEL, flow store or Postgres*: 502 or 503 pages that decide nothing.
  - *Rate*: per-IP 120/min from the Connect router. Each step consumes one-time entries, so brute force on
    challenges is infeasible (random 256-bit tokens from `randomLinkToken`).
- **Dark-release prerequisite (not this slice)**: a ZITADEL web client whose redirect URIs include
  `https://connect.mctl.ai/collab/callback`, plus `cmd/api` wiring of `COLLAB_UI_ENABLED` and the client settings
  (M1e).
