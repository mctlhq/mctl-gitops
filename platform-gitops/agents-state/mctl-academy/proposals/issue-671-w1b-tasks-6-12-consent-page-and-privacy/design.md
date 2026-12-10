# Design: issue-671-w1b-tasks-6-12-consent-page-and-privacy

## Current state

Pinned to main `b6d28de209fdd5dac9c97779b6e2e2c63612d13c` (merge of #663,
the request fence for #661).

OAuth provider and invariants

- `server/academy/mcp-auth.mjs:21-86` freezes the invariants: scopes
  `["academy:progress.read", "offline_access"]` (:29), `loginPage: "/login"` (:51),
  `consentPage: "/oauth/consent"` (:52), refresh TTL 30 days (:47), access TTL
  15 min (:46). `/oauth2/consent` is deliberately left open for the consent page
  while `/oauth2/get-consent(s)`, `/update-consent`, `/delete-consent` are blocked
  (:75-82). `mcpAuthProviderOptions` passes `consentPage` to the provider (:177).
- `server/auth.mjs:409-439` (`handleAuthRequest`): when the flag is on and
  `needsFence(rel)` (`server/academy/oauth-fence.mjs:16-24`, includes
  `/oauth2/consent`), the server captures a stamp `"<uuid>/<pg_current_snapshot>"`
  (`server/auth.mjs:196-205`) before better-auth runs. If the capture fails on
  `/oauth2/consent` it answers `503 { error: "temporarily_unavailable" }`
  (:433-435). The "generation the fence expects" is therefore the server's own
  request-start snapshot; the client holds no generation and must not invent one.
- The consent contract is exercised in
  `tests/academy-mcp-auth-provider.test.mjs:136-150` and
  `tests/oauth-fence.test.mjs:140-158`: the provider redirects to
  `/oauth/consent?<signed query>`, and the page answers with
  `POST /api/auth/oauth2/consent` JSON `{ accept, oauth_query }` where
  `oauth_query` is the page's query without `?`. The answer is 200 with
  `{ url }`; `outcomeOf` (`tests/oauth-fence.test.mjs:122-129`) classifies it as
  a code, a redirect back to `/oauth/consent` (refused stale write), or
  `error=<x>` on the redirect URI.
- `docs/mcp-oauth-request-fence.md:29-32` and `:183-187` define what the page
  must handle: the redirect back to the consent page and `error=server_error`,
  and blocking double submission. Owner decisions D1-D3 (:166-181) accept that a
  page rendered before a revocation and submitted after it is a new grant until
  the signed query expires (600 s), and that two parallel first-time submissions
  give one code and one `server_error`.

Client

- Router: `client/src/router/index.ts:17-38` has no `/oauth/consent` and no
  `/login`. `client/src/router/router.test.ts:27` asserts the router's static
  paths equal `STATIC_SPA_PATHS`.
- `client/src/seo/spaRoutes.mjs:10-17` `STATIC_SPA_PATHS` and `:30`
  `NOINDEX_PATH_PREFIXES = ["/mock", "/dashboard", "/mistakes", "/admin"]`.
  `server/spa.mjs:59-72` (`classifySpaPath`) answers 404 for anything else;
  `:185-196` gives noindex pages `noindex, follow` and their own canonical.
- `server/middleware/security-headers.mjs:21-32` CSP: `connect-src 'self' ...`,
  `form-action 'self'`, `frame-ancestors 'none'`; `:43` `X-Frame-Options: DENY`;
  `:72-74` `X-Robots-Tag` from `isNoindexRoute`.
- `scripts/build-content-bundle.mjs:189-214` writes the sitemap from a fixed list
  (`/`, `/practice`) plus catalog courses; a new route is not added automatically.
- `client/src/components/ConnectedAppsDialog.vue`:
  - `SCOPE_LABELS[scope] ?? "Other access"` (:15-18, :46-48): a prototype key
    (`constructor`, `toString`) returns a function, not the fallback (P3).
  - `load()` (:23-32) has no sequencing: the `watch` on `open` (:34-40) and the
    reload after a revoke (:73) can overlap, and the older answer can land last
    (P3 load race).
  - `target`/`revokeError` (:55-57) are not reset when the dialog closes, so a
    pending confirmation can reappear on the next open (P3 target reset).
- `client/src/components/UserNav.vue:24-41` shows "Connected apps" only when
  `GET /api/sign-in-options` returns `connectedApps: true`
  (`server/app.mjs:152-154`, true only with `mcpAuthConfig`). `handleLogout`
  (:117-120) calls `authClient.signOut()` only; it does not touch grants, which
  matches the owner decision that web sign-out does not disconnect.
- `client/src/components/returnPath.ts:8-25` `safeReturnPath`/`currentReturnPath`
  give a same-origin return target for sign-in.
- `client/src/components/ConfirmDialog.vue` and `@mctlhq/ui` (`MButton`,
  `MModal`) are the existing UI building blocks; `@mctlhq/ui@0.21.0`, Vue 3.5,
  vitest + `@vue/test-utils` + jsdom (`client/package.json`). There is no axe
  dependency anywhere.
- `e2e/connected-apps.spec.ts` is the pattern for a client-only browser test
  with every `/api/*` mocked; `playwright.client.config.ts:7` lists the specs.

Server routes and data

- `server/routes/account-connections.mjs:11-21` reads `oauthClient.name` for the
  connections list; the router is mounted only with `mcpAuthConfig`
  (`server/app.mjs:169-174`) and guarded by `requireSameOrigin`.
- What a connected app can read: `academy_get_progress`
  (`server/academy/progress-tool.mjs:48-74`) returns `calculateProgressStats`
  (`shared/progress.mjs:69-139`: `totalBankQuestions`, `totalAttempted`,
  `totalCorrect`, `overallAccuracy`, `totalMistakes`, `totalUnseen`,
  `solvedPercent`, `domainProgress`) plus a `scope` label for server-recorded
  attempts. No answer text, question text, e-mail or name.
- Logging: `server/middleware/request-log.mjs:1-17` logs path, status, duration
  and a code-shaped error only, never the query string or body.

Privacy

- `PRIVACY.md:15` already lists the fence marker ("Which MCP apps you authorized
  or removed access for ... only where connecting apps is enabled"). There is no
  row for consents or token hashes, no host disclosure, no revocation path, and
  "Deleting your account" (:56-61) does not mention grants.
- The accepted #637 plan (agents-state `issue-637-.../design.md`, "Privacy
  preconditions") lists the six statements PRIVACY.md must add and says "The
  consent page must show the same text."

Deployed state checked:

- `mctl_get_service_config(labs, mctl-academy)`: image tag `0.1.107`, host
  `academy.mctl.ai`, port 8080, `base-service`, database present.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`: `env` holds only
  `APP_ENV: production` and `MCTL_ACADEMY_STATS_ADMINS`; neither `ACADEMY_MCP`
  nor `ACADEMY_MCP_AUTH` is set in the plain env. Secret env (Vault) was not
  observable from this run, so "off in production" is inferred from the plain
  env and the #637 plan's statement, not observed in Vault.
- Agents-state proposals `issue-634`, `issue-637` (status merged, PR #638),
  `issue-656`, `issue-661` read for plan context.
- Not observed: GitHub issues #634, #637, #661, #663, #666 and their comments
  (no GitHub access in this run); the `@better-auth/oauth-provider@1.7.29`
  sources (`node_modules` absent).

## Proposed solution

### 1. Route, flag-gated at the server

- `client/src/seo/spaRoutes.mjs`: add `export const CONSENT_PATH = "/oauth/consent"`
  and `export const FLAG_GATED_SPA_PATHS = Object.freeze([CONSENT_PATH])`; add
  `"/oauth"` to `NOINDEX_PATH_PREFIXES`. `STATIC_SPA_PATHS` is unchanged.
- `server/spa.mjs`: `classifySpaPath(rawPath, catalog, extraPaths = [])` and
  `createSpaHandler({ ..., extraPaths })` treat `extraPaths` like static pages.
  `server/app.mjs` passes `extraPaths: mcpAuthConfig ? FLAG_GATED_SPA_PATHS : []`.
  With the flag off `/oauth/consent` stays a 404, as today.
- Noindex: `/oauth` in `NOINDEX_PATH_PREFIXES` gives the page `noindex, follow`
  and its own canonical through the existing branch (`server/spa.mjs:185-196`).
  The one flag-off difference is that a 404 under `/oauth/...` carries
  `X-Robots-Tag: noindex, follow` from the security headers, where today the SPA
  handler's `noindex` applies; both are noindex. A test pins it.
- `client/src/router/index.ts`: add
  `{ path: CONSENT_PATH, name: "oauth-consent", component: () => import("../views/OAuthConsentView.vue"), meta: { title: "Connect an app" } }`.
  Lazy-loaded so the main bundle is unaffected. `router.test.ts:27` becomes
  "static paths equal `STATIC_SPA_PATHS` plus `FLAG_GATED_SPA_PATHS`".
- CSP and `X-Frame-Options` unchanged. The decision is sent with `fetch`
  (`connect-src 'self'`), not a `<form>` POST, so `form-action 'self'` never
  meets the cross-origin redirect. Top-level navigation to the redirect URI is not
  restricted by this CSP. `frame-ancestors 'none'` keeps the page out of any host
  webview frame (clickjacking of the Allow button).
- Sitemap: unchanged; a test asserts `/oauth` is absent.

### 2. Shared scope labels and copy

New `client/src/services/oauthConsent.ts`:

- `SCOPE_LABELS` as a `Map` or a null-prototype object, and
  `scopeLabel(scope)` using `Object.hasOwn`, plus `isKnownScope(scope)`.
  `ConnectedAppsDialog.vue` imports `scopeLabel` instead of its own table.
- `parseConsentQuery(search: string)`: reads `client_id` and `scope`
  (space-separated) from the query with `URLSearchParams`, for display only.
  It returns `{ raw, clientId, scopes }` where `raw` is `search` minus the leading
  `?`, untouched. Missing `client_id` or `scope` returns `null`.
- `submitConsent(raw, accept)`: one `fetch("/api/auth/oauth2/consent", { method: "POST", credentials: "same-origin", headers: { "content-type": "application/json" }, body: JSON.stringify({ accept, oauth_query: raw }) })`.
  It returns a typed outcome, using the same classification as `outcomeOf` in the
  fence tests:
  - `{ kind: "redirect", url }`: 200 with a `url` whose origin is not
    Academy's, scheme `http:`/`https:`, and no `error` other than
    `access_denied`;
  - `{ kind: "consent-again", url }`: `url` resolves to Academy's origin and
    `CONSENT_PATH`;
  - `{ kind: "server-error", url }`: `error=server_error` on the redirect URI;
  - `{ kind: "retry" }`: 503, 429, 5xx without a URL, network failure;
  - `{ kind: "signed-out" }`: 401;
  - `{ kind: "invalid" }`: any other 4xx, a non-http(s) URL, or no URL.
- `fetchConsentClient(clientId)` (see 4) returns `{ clientId, clientName }`.
- New `client/src/content/consentCopy.ts` holds the disclosure sentences as
  constants. The page renders them; a test reads `PRIVACY.md` and asserts each
  sentence occurs in its "Connected MCP apps" section, so the two cannot drift.

### 3. `client/src/views/OAuthConsentView.vue`

States: `checking` (reads `/api/sign-in-options` and the session) ->
`unavailable` (flag reports `connectedApps` not true) | `signed-out` | `invalid` |
`ready` -> `submitting` -> `redirecting` | `consent-again` | `server-error` |
`retry`.

Layout, one `h1`: "Connect <app name> to your Academy progress".

- "Who is asking": app name and `client_id` in `<code>`.
- "What it can read": one list item per scope, `scopeLabel(scope)` and the raw
  scope; then the fixed sentences from `consentCopy.ts`.
- "What it cannot read": answers, question text, e-mail, name, account ids.
- "After you allow": stays connected after website sign-out (when
  `offline_access` is present), up to 30 days without use; disconnect any time
  under Connected apps; account deletion removes it.
- Actions: `MButton` "Deny" then `MButton` "Allow", in tab order, both native
  buttons, neither autofocused. Allow is not rendered if any scope is unknown.
- A `role="status"` region for pending and `consent-again` messages and a
  `role="alert"` region for errors.

Behaviour:

- One in-flight guard: `pending` ref checked and set synchronously before the
  `fetch`; both buttons `:disabled="pending"`.
- `redirect`: `window.location.assign(url)`; the state stays `redirecting` so the
  buttons remain disabled.
- `consent-again`: `router.replace(url.pathname + url.search)`, reset the state
  from the new query, re-fetch the client name, and show the "request changed"
  message. Nothing is submitted automatically (D1/D3 stay as accepted).
- `server-error`: alert text plus a link "Return to <app>" with `href=url`.
- `retry`: alert text, `pending` cleared, same signed query kept (valid until
  its server-side expiry).
- `signed-out`: the existing sign-in buttons (reuse what `UserNav.vue` renders
  for signed-out users) with return path `currentReturnPath()`.
- `invalid`: message, no actions.
- `pageshow` with `event.persisted`: clear `pending` and re-evaluate, so a page
  restored from bfcache is not stuck. A reload re-renders from the URL; a second
  submission of the same signed query is accepted behaviour (D1).
- The view never logs the query, the redirect URL or the outcome to the console
  or to analytics. The Umami page-view beacon records the page address: the
  router's `afterEach` / analytics call for this route must send the path
  without the query (check how Umami is invoked in `client/index.html` and strip
  the query for `oauth-consent`); a test asserts it.

### 4. Client name lookup

`server/routes/account-connections.mjs` gains
`GET /client/:clientId` (mounted, like the router, only with the flag on):
`requireSameOrigin`, session required (401 otherwise), `CLIENT_ID_RE` check,
`SELECT "clientId", name FROM "oauthClient" WHERE "clientId" = $1 AND disabled IS NOT TRUE`,
answers `{ clientId, clientName }` with `Cache-Control: no-store`, or 404
`unknown_client`. It returns no redirect URI, secret, scope or metadata.
It reveals only the name of a registered client to a signed-in learner, and
clients are operator-registered (`allowDynamicClientRegistration: false`). The
column name for the disabled flag is taken from
`migrations/1755200000000_oauth-provider-schema.mjs` at implementation time.

### 5. ConnectedAppsDialog P3s

- Load race: a module-level `let loadSeq = 0`; `load()` captures `const seq = ++loadSeq`
  and applies its result only if `seq === loadSeq`.
- Target reset: in the `open` watcher, on `false` set `target = null`,
  `revokeError = null` (unless `pending`, which `ConfirmDialog` already makes
  non-dismissible).
- Labels: import `scopeLabel` from `services/oauthConsent.ts`.

### 6. PRIVACY.md

- Add a table row "Connected MCP apps (only where connecting apps is enabled)":
  client name, scopes, resource, consent time, hashes of access and refresh
  tokens; why: so the app you allowed can read your progress and you can
  disconnect it; source: your consent; retention: until you disconnect it, the
  refresh token expires (30 days without use), or account deletion; backups about
  14 days.
- New section "Connected apps (MCP)": what an app can read (progress counts
  only, per course, server-recorded attempts), what it cannot (answers, question
  text, e-mail, name, account ids); host disclosure (leaves Academy, host's own
  terms, may go to the host's model provider); per-client, explicit consent;
  signing out of the website does not disconnect an app; disconnect under
  Connected apps takes effect on the app's next request; account deletion removes
  every connection immediately; Academy stores token hashes only, never logs
  tokens, consent queries or answers, and never uses an app's token to call any
  other service.
- "Deleting your account": add "and every connected app's access".
- Whether the section is headed "not yet available" until G1b-issue is an open
  question for the owner.

### Consent copy (draft for owner review)

- "<App> wants to read your progress in mctl Academy."
- "It can read counts only: how many questions you attempted, got right and have
  not seen, overall and per domain, for one course at a time. Only attempts saved
  to your account are counted."
- "It cannot read your answers, the questions, your e-mail address, your name or
  any account id."
- "What it reads leaves Academy. The app's own terms then apply, and it may pass
  the data to its AI model provider."
- "It stays connected after you sign out of this website, for up to 30 days
  without use. Signing out does not disconnect it." (only with `offline_access`)
- "You can disconnect it at any time under Connected apps in your account menu.
  Deleting your account disconnects every app."

## Alternatives

- **Server-rendered consent page (Hono HTML) instead of a Vue view.** Keeps the
  page out of the SPA and needs no client bundle, but duplicates head tags, CSP
  handling, sign-in and styles outside the one client the app has, and the
  #637 plan places the page in the Vue client. Dropped.
- **Register `/oauth/consent` in `STATIC_SPA_PATHS` unconditionally.** Simplest,
  but it changes flag-off behaviour (404 becomes 200) against the #637 rule that
  flag-off behaviour stays as today. Dropped in favour of flag-gated extra paths.
- **Read the client name from the provider's own public-client endpoint, or
  render only the `client_id`.** The provider endpoint could not be verified for
  1.7.29 here, and showing only an id fails "which client" for an informed
  consent. A narrow Academy route over a table it already reads
  (`account-connections.mjs:20`) is the verifiable option; the provider endpoint
  stays an open question.
- **A client-side generation token or nonce in the decision.** The fence is the
  server's request-start snapshot (`server/auth.mjs:196-205, 428-436`); a client
  token would add nothing the database checks and would invite a second, weaker
  fence. Dropped.

## Platform impact

- Migrations: none. Schema unchanged.
- Backward compatibility: with `ACADEMY_MCP_AUTH` off, the route is not served
  (404 as today), the connections router and the new client-name route are not
  mounted, CSP and sitemap are unchanged. Only `X-Robots-Tag` on a 404 under
  `/oauth/` changes from `noindex` to `noindex, follow`; both remain noindex.
- Resources: one lazy-loaded view chunk; one indexed primary-key read per consent
  page view when the flag is on. No new dependency (unless the owner chooses axe
  for tests, dev-only).
- Risks and mitigations:
  - Open redirect through the answer URL: only follow `http:`/`https:` URLs
    returned by the provider, which validated them against the registered
    redirect URI; never read a redirect target from the page's own query.
  - Clickjacking of Allow: `frame-ancestors 'none'` and `X-Frame-Options: DENY`
    unchanged; tests pin them on `/oauth/consent`.
  - Double submission: one in-flight guard per page; cross-tab duplicates are
    the accepted D3 outcome, handled as `server-error`.
  - Stale page after revocation: accepted D1; the page cannot detect it, and the
    copy states how to disconnect.
  - Query leakage via analytics or logs: query stripped for this route; server
    logs are path-only already; tests assert both.
  - Copy drift between page and PRIVACY.md: shared constants plus a test.
  - Missing `/login`: a signed-out learner cannot complete the provider's login
    redirect; the page itself handles 401 by offering sign-in with a return to
    the consent URL, but `/login` stays a pilot blocker outside this scope.
- Deployment: none. No flag change, no client registration, no release.

## Amendment 2026-12-02 (independent review, mctlhq/mctl-academy#671 comment 7330301500)

Binding for the implementer; text-only change to this proposal.

1. **`/login` is part of this slice.** Verified on main (6ef79830): `loginPage: "/login"`
   exists only in `MCP_AUTH_INVARIANTS` (`server/academy/mcp-auth.mjs:51`); the client
   router has no such route, so the catch-all serves the not-found page and a signed-out
   learner can never reach `/oauth/consent`. The slice adds a flag-gated `/login` SPA
   route (same flag gate and noindex treatment as `/oauth/consent`) that reuses the
   existing sign-in methods and returns the learner to the pending authorization.
   The implementer grounds the return mechanism in the pinned provider source
   (`@better-auth/oauth-provider` 1.7.29, the `loginPage` redirect and the signed
   `oauth_query`), and the page accepts no free-form return URL: the only target is the
   provider authorize endpoint on the same origin with the signed query intact (no open
   redirect).
2. **Fence refusals are tested on the page.** For each refusal class the page can
   receive (stale decision after revoke and re-consent, expired signed query, lost
   race), a test asserts the user-visible outcome and that "Allow" is not offered again
   without a fresh authorization. Reuse the cases of `tests/oauth-fence.test.mjs`
   (`outcomeOf`, :122-129 and the redirect case :140-158) instead of re-implementing
   them.
3. **Client name via the provider where possible.** `/oauth2/public-client` (GET,
   session) and `/oauth2/public-client-prelogin` (POST) exist in 1.7.29. Prefer them over
   a new Academy route; if the Academy route is kept, justify it. Either way a test
   pins that only allow-listed public fields (no audit `metadata`) are returned.
4. **Expiry** stays server-authoritative; the signed-query expiry parameter name is not
   depended on.
5. **PRIVACY.md retention numbers** must match what the ledger sweep (#669) implements
   (token hashes up to the refresh TTL plus one hour, ledger rows up to one day after the
   last token). The PRIVACY section is merged together with the sweep, or states "not yet
   available" until then. The owner still approves the exact consent copy.
