# Tasks: issue-1238-feat-agent-connect-m1d-trusted-decide-pa

Parent: issue-1230 proposal (mctl-gitops `e3571ca5`, digest
`sha256:055d11950112d4576cc8462b3968d3ed0b64d8e20b1e1e4b4be16b1063c948fb`), task 5 and design sections 3 and 6.
Commits carry `Agent:` trailers.

- [ ] 1. Add `internal/collab/reads.go` with `ProjectFacts`, `InvitationDetail`, `GrantDetail`,
  `(*Store).GetInvitationFor(ctx, id, signer)` and `(*Store).GetGrantFor(ctx, id, signer)`. Check order:
  invalid or unknown gives `ErrNotFound`; an unbound signer gives `ErrWrongSigner`; archived is returned as data.
  Database errors are wrapped. DoD: compiles, `go vet` is clean, and the Postgres tests T-R1/T-R2 pass.
- [ ] 2. (depends on 1) Add `internal/api/collab_decide_page.go`: `CollabPagesOptions` plus `enabled()`,
  `CollabPageStore` with a compile-time assertion against `*collab.Store`, path, cookie and flow-kind constants,
  `collabDecider`, `collabPageRoutes()`, and the link, start, callback and confirm handlers copied from
  `deploy_approval_page.go`, with `redirect_uri = auth.ConnectBaseURL + collabCallbackPath`. DoD: no symbol
  collides with `handlers_collab.go`; `auditCollab` and `collabErrorCode` are reused; nothing reads
  `auth.UserFromContext`.
- [ ] 3. (depends on 2) Add the shown-field digest (`collabShownDigest`), the allowed-decision function
  (inviter: confirm on `pending_owner`; recipient: accept and decline on `pending_recipient`, decline on
  `pending_owner`; owner: confirm on a `pending_owner` grant; nothing when expired or archived), and the
  indistinguishable `collabPageNotFound()` renderer. DoD: a unit table test of allowed decisions passes.
- [ ] 4. (depends on 2) Add store error mapping at confirm, including `ErrLimitMembers` (409 page, audit `failed`
  with `collab_limit_members`), `ErrAlreadyMember`, `ErrNotMember`, `ErrStateConflict` and `ErrExpired`, and 503
  for any other error. Add the `TenantAuthzMode != principal` 503 guard on every step. DoD: covered by T-P6, T-P7
  and T-P9.
- [ ] 5. (depends on 2) `internal/api/router.go`: add the field `CollabPages *CollabPagesOptions` and one mount
  block in `NewRouter` that copies `*opts.Connect` and sets `Pages` when it is nil and `CollabPages.enabled()`.
  DoD: no other `Options` field, `interfaces.go`, `openapi.yaml`, `cmd/`, `helm/` or `docs/` is touched (checked
  with `git diff --stat`).
- [ ] 6. (depends on 2-5) Tests below. Run them with a real Postgres (`TEST_DATABASE_URL`, `go test -p 1 ./...`)
  locally before the PR, plus `go fmt`, `go vet` and `golangci-lint`.
- [ ] 7. (depends on 6) T13 mutation run for this slice, recorded in the PR description: delete in turn (a) the
  signer binding (pass the bound principal from the store record instead of the sign-in principal, or drop the
  bound check in `GetInvitationFor`/`GetGrantFor`), (b) the shown-digest compare, (c) the `Flow.Take` of the
  decide entry (replace it with a get), and (d) the `auth.ConnectBaseURL` binding (use `r.Host`). Each mutation
  must fail a named test (a: T-P3/T-R1; b: T-P5; c: T-P4; d: T-H2). DoD: a table of mutation, failing test and
  revert in the PR body.

## Tests

Store reads (Postgres, `internal/collab/pg_test.go` style, skip loudly without `TEST_DATABASE_URL`)
- [ ] T-R1. `GetInvitationFor`: the inviter and the recipient get the record with project title, owner tenant,
  revision and archived flag. A third principal and the project owner who is not the inviter get `ErrWrongSigner`
  (if applicable). An unknown or malformed id gives `ErrNotFound`. On an archived project a non-bound signer still
  gets `ErrWrongSigner` (visibility mutation: removing the bound predicate fails this test).
- [ ] T-R2. `GetGrantFor`: the owner gets the record; the grantee, another member and an outsider get
  `ErrWrongSigner`; the archived ordering is the same as T-R1; an unknown id gives `ErrNotFound`.

Page tests with the fake ZITADEL (`newBasketEnv` IdP), `internal/api/collab_decide_page_test.go`
- [ ] T-P1. Happy paths: the inviter confirms (`pending_owner -> pending_recipient`), the recipient accepts
  (membership created), the recipient declines, and the owner confirms a grant (`active`, activated revision
  recorded). Each writes an `auditCollab` `succeeded` entry with ids only.
- [ ] T-P2. Fresh sign-in: the authorize URL carries `prompt=login`, `max_age=0`, S256 and a nonce, with
  `redirect_uri == "https://connect.mctl.ai/collab/callback"`. A stale `auth_time`, a missing `auth_time`, a wrong
  nonce and a token signed by a wrong key or for a wrong audience are refused, and nothing is decided.
- [ ] T-P3 (T4, T10 page level). Wrong signer: a third principal C, the owner A on B's accept, B on A's confirm, a
  platform admin who is not bound, and a non-owner member on a grant are all refused. Their answers are
  byte-identical to an unknown id, and to an archived project for a non-bound signer (`ErrWrongSigner` before
  `ErrArchived`). State is unchanged (re-read from the store), and a `denied` audit entry is written with the
  precise refusal code.
- [ ] T-P4 (T2). Replay: a second POST of the same confirm form gives 400 and the store is called once. A second
  callback with the same state gives 400. A confirm from another browser cookie gives 400. A second accept on an
  already accepted invitation (new sign-in) shows "nothing to decide", and a forced confirm is refused 409.
- [ ] T-P5. Digest binding: changing the project title, archiving it, bumping the revision, changing the expiry or
  the state between callback and confirm gives 409, and the store write is not called.
- [ ] T-P6 (T3). Expiry: an invitation or grant past `expires_at` at callback offers no decision. A grant that
  expires between callback and confirm is refused 409 at confirm. The decide entry is refused after
  `collabChallengeTTL` (fake clock).
- [ ] T-P7. `ErrLimitMembers` at accept gives a 409 page naming the limit, audit `failed` with refusal
  `collab_limit_members`, and the invitation stays `pending_recipient`.
- [ ] T-P8. A decision outside the allowed set (for example `accept` posted by the inviter) gives 400 and nothing
  is decided.
- [ ] T-P9. Dark contract: `TenantAuthzMode` shadow or off gives 503 on every step. A flow store failure gives 503.
  A store read failure gives 503, never the not-found page.

Host binding and bearer (T17, T10)
- [ ] T-H1 (T17). Through `NewRouter`: `/collab/invitations/{id}` and `/collab/callback` answer 404 on the main
  host and on an unknown host, 503 `connect_unavailable` on the Connect host while not ready, 400
  `connect_host_invalid` for `connect.mctl.ai:8443`, 404 when ready with `UIEnabled=false`, 404 when ready with
  `UIEnabled=true` but `CollabPages` incomplete, and 200 only when all are set.
- [ ] T-H2 (T17). A forged `Host: evil.example` routed directly to `collabPageRoutes()`, and `X-Forwarded-Host` /
  `X-Forwarded-Proto` / `Forwarded` headers on the Connect host, do not change the `redirect_uri` or any link. The
  cookie is `__Host-mctl_collab_page`, `Secure`, `HttpOnly`, `SameSite=Lax`, `Path=/`, with no `Domain`.
- [ ] T-H3 (T10). No bearer confirm: requests with a valid Connect-audience bearer of the bound signer to
  `/collab/confirm` without a flow entry are refused. A walk of the main and Connect routers finds no route other
  than `/collab/confirm` whose handler reaches `ConfirmInvitation`/`AcceptInvitation`/`ConfirmGrant` (`fakeCollab`
  records zero such calls across every `/api/v1/collab/*` route). `CollabStore` still lacks these methods
  (reflection check).
- [ ] T-H4. Path agreement: the `decide_url` returned by M1c's `requestInvitation`/`requestGrant` (through
  `collabRoutes` with `fakeCollab`) starts with `auth.ConnectBaseURL + collabInvitationPagePrefix` /
  `collabGrantPagePrefix`.
- [ ] T-H5. Regression: the existing `connect_host_test.go`, `handlers_collab_*_test.go`,
  `deploy_approval_page_test.go` and `internal/mcp` `server_test.go` tool count pass unchanged.

## Rollback

The slice is dark: `Options.CollabPages` is set nowhere outside tests, so a revert of the PR (the new files
`internal/collab/reads.go`, `internal/api/collab_decide_page.go` and its tests, plus the one field and mount block
in `router.go`) restores M1c behaviour with no data migration. If a later environment has enabled it, setting
`COLLAB_UI_ENABLED=false` (M1e wiring) or Connect not ready makes the M1b wrapper answer 404 or 503 for every
`/collab/*` path immediately. Decisions already made are ordinary store transitions that the owner can undo with
the existing REST revoke and remove routes.
