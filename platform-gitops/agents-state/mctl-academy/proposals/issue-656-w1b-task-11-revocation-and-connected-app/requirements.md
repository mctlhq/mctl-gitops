# W1b task 11: revocation and Connected apps (flag off, synthetic only)

## Context

Issue #656 (child of #637, epic #634) asks for W1b task 11: a signed-in learner
can list the MCP apps they connected to Academy and revoke one, and revocation
must be real. Today, 0.1.106 runs with `ACADEMY_MCP` and `ACADEMY_MCP_AUTH`
off. The OAuth tables exist in production, created by
`migrations/1755200000000_oauth-provider-schema.mjs`. With the flag on, the
`@better-auth/oauth-provider` 1.7.29 plugin issues opaque, hashed access tokens
(900 s) and `offline_access` refresh tokens (30 days, rotated on every use).
`server/academy/bearer.mjs` verifies each access token with one SQL statement.
No route lists or revokes a grant, and two revocation gaps were carried forward
from #650:

- **G1b-B3.** The installed provider does not check consent in its refresh
  grant (`handleRefreshTokenGrant`) or in its code exchange
  (`handleAuthorizationCodeGrant`). After `POST /oauth2/delete-consent`, the
  refresh token still mints access tokens. `/mcp/me` refuses those tokens only
  while no consent exists, so a later consent would bring them back.
- **G1b-B4.** `oauthAccessToken.sessionId` is `ON DELETE SET NULL`. When a
  session row is deleted without better-auth's `session.delete` hooks (direct
  SQL or a cascade), the access token loses its session reference. It then
  passes the verifier until its 900 s TTL ends.

This proposal closes both gaps in the database, where every path that removes a
consent or a session meets them. It adds a flag-gated `GET`/`DELETE
/api/account/connections` and a "Connected apps" dialog in the account menu.
All tests are synthetic. Production with the flags off answers every request
exactly as 0.1.106 does. The one production effect is one migration that adds
a grant table, functions and triggers, one of them on `verification`, which sign-in
uses, and changes one foreign-key action. It refuses to run if any OAuth consent or
token row exists.

## User stories

- AS a signed-in learner I WANT to see which apps I connected, what they may
  read and when I allowed it SO THAT I know who can read my progress.
- AS a signed-in learner I WANT to disconnect one app and have every token it
  holds stop working at once SO THAT revoking is real and does not wait for a
  TTL.
- AS a learner who connected the same app on another account, or several apps,
  I WANT a revocation to affect only the one (learner, app) pair SO THAT my
  other grants keep working.
- AS the operator I WANT every consent removal and every session deletion,
  however it happens, to invalidate the matching tokens SO THAT no code path
  can leave a working token behind.
- AS a learner using Academy with the flags off, as a guest or offline, I WANT
  nothing to change SO THAT this unreleased feature cannot affect me.

## Acceptance criteria (EARS)

### Flag gating and production behaviour

- WHILE `ACADEMY_MCP_AUTH` is not exactly `on` THE SYSTEM SHALL NOT mount
  `/api/account/connections`. Every method on that path, and on any path below
  it, SHALL return the existing `/api/*` catch-all answer (`404
  {"error":"not_found"}`).
- WHILE `ACADEMY_MCP_AUTH` is not exactly `on` THE SYSTEM SHALL return
  `GET /api/sign-in-options` byte-identical to 0.1.106 (`{"zitadel": ...}` and
  no other member). The account menu SHALL show no "Connected apps" item and
  make no request to `/api/account/connections`.
- WHILE `ACADEMY_MCP_AUTH=on` THE SYSTEM SHALL add `"connectedApps": true` to
  `GET /api/sign-in-options` and mount the connections router.
- WHILE any flag value THE SYSTEM SHALL leave guest, offline and attempt-sync
  behaviour of the web client unchanged, and SHALL leave the CSP, frame and
  other security headers of every response unchanged.

### List (`GET /api/account/connections`)

- WHEN a request with a valid better-auth session passes the same-origin guard
  THE SYSTEM SHALL answer `200` with `Cache-Control: no-store` and a body
  `{"connections":[{"clientId","clientName","scopes","consentedAt"}]}`. The list
  holds exactly the caller's `oauthConsent` rows joined to `oauthClient`, one item per
  client (the union of its consents' scopes and the earliest consent time),
  ordered by `consentedAt` descending, then `clientId`.
- THE SYSTEM SHALL emit exactly these fields per item: `clientId` (the public
  client identifier, which is also the revoke handle), `clientName`
  (`oauthClient.name`, or `null`), `scopes` (the consent's scope strings) and
  `consentedAt` (`oauthConsent.createdAt`, ISO 8601). The response SHALL NOT
  contain any token, token hash, authorization code, client secret, redirect
  URI, session id, user id, e-mail, name or any other learner's row.
- IF the request has no valid session THEN THE SYSTEM SHALL answer `401
  {"error":"Authentication required"}` and read no OAuth table.
- IF the list query fails THEN THE SYSTEM SHALL answer `500
  {"error":"connections_unavailable"}`, never `200` with an empty list.
- THE SYSTEM SHALL accept no user id, consent id or other learner identifier
  as input to either method. The user is always `session.user.id`.

### Revoke (`DELETE /api/account/connections/:clientId`)

- (An empty segment or a `..` segment never reaches the handler and gets the
  catch-all `404`; `%2F` reaches it as `/` and gets `400`.)
- WHEN a signed-in learner revokes a `clientId` THE SYSTEM SHALL, in one
  database transaction, delete the caller's `oauthConsent` row for that client
  and delete every `oauthAccessToken` and `oauthRefreshToken` row, and every
  pending authorization code (`verification` row of type
  `authorization_code`), of the pair (`session.user.id`, `clientId`). It then
  answers `204`.
- THE SYSTEM SHALL answer `204` whether or not a consent existed. This covers
  a first revoke, a repeat revoke, an unknown `clientId`, a `clientId` that
  only another learner has connected, and a revoke that loses a race to a
  concurrent revoke. The response SHALL be identical in every one of these
  cases and SHALL NOT reveal whether the client or any other learner's grant
  exists.
- IF a `clientId` that reaches the handler is longer than 255 characters or
  contains a character
  outside `[A-Za-z0-9._~-]` THEN THE SYSTEM SHALL answer `400
  {"error":"invalid_client_id"}` and touch no row.
- IF any statement of the revocation fails, or the transaction cannot commit,
  THEN THE SYSTEM SHALL roll back the whole transaction, leave the consent,
  tokens and codes as they were, and answer `500
  {"error":"revocation_failed"}`. It SHALL NOT answer `2xx`.
- IF the revocation transaction is chosen as a deadlock victim (SQLSTATE
  `40P01`) or hits a serialization failure (`40001`) THEN THE SYSTEM SHALL
  retry it once, and answer `500` if the retry also fails.
- IF the request has no valid session THEN THE SYSTEM SHALL answer `401` and
  touch no row.
- IF the request carries `Sec-Fetch-Site: cross-site`, or an `Origin` that is
  not the configured `PUBLIC_BASE_URL` origin (loopback only when unset) THEN
  THE SYSTEM SHALL answer `403` from `requireSameOrigin` and touch no row. This
  is the same guard as `DELETE /api/account`, and the same applies to `GET`.
- WHEN a request uses `POST`, `PUT` or `PATCH` on any connections path,
  including with the simple-request content types `text/plain`,
  `application/x-www-form-urlencoded` and `multipart/form-data` THE SYSTEM
  SHALL NOT revoke anything. The request falls through to the existing
  `/api/*` catch-all `404`.
- THE SYSTEM SHALL rate-limit `DELETE` with the existing `rateLimit()`
  middleware with its own bucket of 30 requests per 10 minutes per IP, so a
  learner can disconnect several apps in a row.

### Database-level revocation (G1b-B3), every path

Every authorization code opens one **grant**: a ledger row keyed by the code's
`verification.identifier`, which the provider copies into
`authorizationCodeId` on every access and refresh row of that grant, through
every rotation.

- WHEN an authorization code is stored THE SYSTEM SHALL, in the same statement,
  require a consent of (`userId`, `client_id`) that covers every requested scope
  and create the grant row. IF the stored value cannot be read as JSON, or lacks
  the user, client or scope THEN THE SYSTEM SHALL reject the insert.
- IF an access or refresh row with a non-null `userId` is inserted without both a
  consent covering every scope of the row **and** the grant row named by its
  `authorizationCodeId` THEN THE SYSTEM SHALL reject the insert.
- WHEN an `oauthConsent` row is deleted by any path (the new route, the
  provider's `/oauth2/delete-consent`, a cascade from `"user"` or `oauthClient`
  deletion, or direct SQL) THE SYSTEM SHALL, in the same transaction, delete the
  pair's grant rows, their codes, and its refresh and access rows.
- WHEN a consent is updated so that its scopes no longer contain every scope they
  held before, or its `userId` or `clientId` changes, THE SYSTEM SHALL do the
  same for the old pair.
- WHEN a grant was removed THE SYSTEM SHALL issue nothing for it afterwards,
  however long a request that started before the removal stays in flight, and
  whether or not the learner grants the same client again.
- WHEN a token issue runs concurrently with a revocation, a narrowing, an account
  or client deletion, or a sign-out THE SYSTEM SHALL NOT fail the account
  deletion, the client deletion, the revocation or the sign-out because of a
  deadlock.
- WHEN a refresh token of a revoked pair is presented to
  `/api/auth/oauth2/token` THE SYSTEM SHALL answer `invalid_grant`. This holds
  even after the learner later grants a new consent to the same client.
- WHILE any flag value THE SYSTEM SHALL store every `verification` row that is not
  an authorization code exactly as before, whatever text the client put in it.
- WHILE `ACADEMY_MCP_AUTH=on` THE SYSTEM SHALL route
  `/api/auth/oauth2/get-consent`, `/oauth2/get-consents`,
  `/oauth2/update-consent` and `/oauth2/delete-consent` to the existing
  blocked-path answer. The connections route is the single learner-facing
  surface. The database rules above still hold for any path that is not blocked.

#### Known residual, not accepted by approving this proposal

An authorize request, or a consent submission, that passed its consent check
**before** a revocation still stores a code if the learner grants the same client
a consent covering its scopes before that code is inserted. The code keeps the old
request's PKCE challenge, redirect URI and session, which must still exist at
exchange. It grants nothing that a fresh authorization under the new consent would
not. The ledger cannot close this: nothing records which consent the request read.
No time bound is claimed for it. It is an open G1b blocker that needs a separate,
explicit owner decision before any real client is connected; approving this
proposal does not decide it.

### Session deletion (G1b-B4)

- WHEN a `session` row is deleted by any path, with or without better-auth's
  hooks THE SYSTEM SHALL delete, in the same statement, every
  `oauthAccessToken` row whose `sessionId` names it (`ON DELETE CASCADE`). The
  next use of such a token SHALL be refused by `/mcp/me`.
- WHEN a session is deleted THE SYSTEM SHALL keep `offline_access` refresh
  tokens that name it, with `sessionId` cleared (`ON DELETE SET NULL`, as
  today). This follows the owner decision of 2026-11-29 that an
  `offline_access` grant survives sign-out. A refresh then issues an access
  token with `sessionId` NULL.
- THE SYSTEM SHALL treat an access token whose `sessionId` is NULL as one that
  never had a live session at issue (issued by a refresh after its session
  ended). After this migration a deleted session can no longer produce a NULL
  `sessionId` on an access token, so no further marker is needed.

### Account deletion

- WHEN `DELETE /api/account` runs for a learner who has consents, tokens,
  pending codes and unrelated `verification` rows, including a `value` that is
  not JSON THE SYSTEM SHALL delete the account in its existing single
  statement and answer `200`. No OAuth row or trigger SHALL make it fail.

### UI: "Connected apps"

- WHILE the learner is signed in and `/api/sign-in-options` reports
  `connectedApps: true` THE SYSTEM SHALL show a "Connected apps…" item in the
  account menu (`client/src/components/UserNav.vue`). It opens a dialog that
  lists each connection's client name, its scopes in plain language with the
  raw scope string, and its consent time, plus a "Disconnect" button.
- THE SYSTEM SHALL render the client name and scope strings as text only (Vue
  text interpolation, never `v-html`). A connection without a name SHALL show
  "Unnamed app" followed by its `clientId`.
- WHEN "Disconnect" is chosen THE SYSTEM SHALL ask for confirmation through
  `ConfirmDialog`. On `204` it SHALL reload the list. On any other status or a
  network failure it SHALL show an error (`role="alert"`) and keep the item.
- IF the list fails to load (non-2xx, network error or malformed body) THEN
  THE SYSTEM SHALL show "Could not load your connected apps." with a Retry
  button, and SHALL NOT show "No apps are connected."
- WHILE the learner is a guest, or `connectedApps` is absent or false, or
  `/api/sign-in-options` fails THE SYSTEM SHALL show no "Connected apps" item.
- THE SYSTEM SHALL keep the dialog accessible: `MModal` focus trap, Escape and
  focus return; a list with an accessible name; a button name that includes the
  client name (for example "Disconnect Example Host"); status text in
  `role="status"`.

## Out of scope

- Tasks 5 (operator client script), 6 (consent page), 12 (docs and PRIVACY.md)
  and 13 (test-list wiring beyond adding the new files of this task), and
  G1b-B1/B2.
- Any change to sign-out behaviour. An `offline_access` grant keeps surviving
  an ordinary sign-out (owner decision 2026-11-29).
- Disabling a client, client deletion tooling, or showing client icons or
  URLs.
- Any GitOps, Vault, Portal or ZITADEL change, any deploy, turning on either
  flag anywhere, registering a real client, or issuing a real token.
- A runtime content-safety check (CLAUDE.md forbids one; not touched).

## Open questions

- The #637 T-list was checked in review against mctl-gitops `fb7ca4e`: T7 and
  T9 are carried as written there. #637 T6 is revocation through
  `/oauth2/revoke` and stays covered by the existing bearer suite, which must
  pass with the new triggers installed. Tests new in this task are numbered
  `R…` so they do not collide with #637 ids.
- Removing old grant rows (garbage collection) is deferred while the flags are
  off. It is needed before real use; age alone is not a safe rule, because a
  refresh chain can live indefinitely (design.md "Platform impact").
- There is no "account page" in the client today. The account surface is the
  `UserNav.vue` menu (sign-out, delete account). This proposal puts "Connected
  apps" there as a dialog. It adds no SPA route, so `server/spa.mjs` and its
  404 handling stay unchanged. If the owner wants a separate `/account` page,
  that is a later change.
- A `DELETE` without `Origin` and without `Sec-Fetch-Site` is accepted when it
  carries a valid session cookie. This is the same guard as `DELETE
  /api/account`. A browser cannot send a cross-origin `DELETE` without a CORS
  preflight, and the app enables no CORS. The owner may ask for a stricter
  "Origin required" rule. That would be a one-line change, but it would differ
  from the account-deletion guard.
- Revocation deletes token rows. It does not mark them `revoked`. #637 item 9
  said "marks ... revoked". Deleting is what the provider itself does in
  `invalidateRefreshFamily` and in `/oauth2/revoke` for access tokens. It also
  avoids the provider's rotation-replay path for revoked refresh rows, and it
  keeps no token hash after the learner disconnects. Flagged so the reviewer
  can confirm the deviation.
- The guard rejects code and token issuance for a client whose consent is never
  stored (for example a client with `skipConsent`). The verifier already
  refuses such tokens, and no such client exists. Task 5 should refuse
  `skipConsent` when it creates clients.

## Amendment 1 (2026-11-30, independent review before approval)

An independent review ran the proposed SQL on PostgreSQL 17 with provider 1.7.29.
Changed: the insert guard checks scopes and locks the user row before the
consent (a narrowing could be undone, and account deletion could deadlock); the
code sweep no longer depends on parsing client-controlled JSON (a `%00` in any
authorize parameter let a code survive revocation); revocation deletes refresh
rows first (revoke and sign-out deadlocked); the migration lock statement was
wrong and now sets `lock_timeout`; the list query was invalid SQL; several tests
could not fail. The accepted residual above is stated for the owner's decision.

## Amendment 2 (2026-11-30, second independent review)

The residual accepted in Amendment 1 was rejected: consent existence does not
identify the grant, and the 600 s bound was not demonstrated. This amendment adds a
grant ledger tied to `authorizationCodeId`, prototyped against provider 1.7.29: all
40 held exchange and refresh cases against revoke, re-consent and narrowing issued
nothing. It also removes the substring match on stored codes, replaces the
migration's row cleanup with a fail-closed check, and makes the lock-order tests
specific. The Amendment 1 text on the guard, the code sweep and the residual is
superseded. One narrower residual remains, stated above as undecided.
