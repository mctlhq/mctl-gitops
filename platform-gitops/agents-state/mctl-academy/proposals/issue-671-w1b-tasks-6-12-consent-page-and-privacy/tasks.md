# Tasks: issue-671-w1b-tasks-6-12-consent-page-and-privacy

All work on a branch from main `b6d28de209fdd5dac9c97779b6e2e2c63612d13c`,
conventional commits, merge commit, no flag change, synthetic data only. Do not
touch PR #667 or #668.

- [ ] 1. Shared route constants — add `CONSENT_PATH`, `FLAG_GATED_SPA_PATHS` and
  the `/oauth` noindex prefix to `client/src/seo/spaRoutes.mjs` (and its
  `.d.mts`). — DoD: `isNoindexRoute("/oauth/consent")` is true; `STATIC_SPA_PATHS`
  unchanged; types updated.
- [ ] 2. Flag-gated SPA path (depends on 1) — `classifySpaPath` and
  `createSpaHandler` accept `extraPaths`; `server/app.mjs` passes
  `FLAG_GATED_SPA_PATHS` only when `mcpAuthConfig` is set. — DoD: flag off,
  `/oauth/consent` is 404; flag on, 200 with `noindex, follow` and own canonical;
  CSP and `X-Frame-Options` identical.
- [ ] 3. Client-name route (depends on nothing) — `GET /client/:clientId` in
  `server/routes/account-connections.mjs`, same-origin, session, `CLIENT_ID_RE`,
  enabled clients only, `{ clientId, clientName }`, `no-store`. — DoD: answers
  only those two fields; 401 signed out; 404 unknown or disabled; not mounted with
  the flag off.
- [ ] 4. Shared consent service (depends on 1) —
  `client/src/services/oauthConsent.ts` with `scopeLabel` (`Object.hasOwn`),
  `isKnownScope`, `parseConsentQuery`, `submitConsent` with the typed outcomes,
  `fetchConsentClient`. — DoD: `oauth_query` is the raw query byte-for-byte; no
  generation or timestamp is sent; non-http(s) URLs classify as `invalid`.
- [ ] 5. Consent copy constants (depends on nothing) —
  `client/src/content/consentCopy.ts` with the draft sentences from design.md.
  — DoD: every disclosure sentence is a named constant used by the view.
- [ ] 6. `OAuthConsentView.vue` and router entry (depends on 1, 3, 4, 5) — lazy
  route `oauth-consent`, states and behaviour as in design.md section 3, existing
  `@mctlhq/ui` components only, analytics page view without the query. — DoD: one
  `h1`; Deny then Allow as native buttons, none autofocused; Allow hidden for an
  unknown scope; single in-flight guard; `pageshow` reset; `router.test.ts`
  updated to `STATIC_SPA_PATHS` plus `FLAG_GATED_SPA_PATHS`.
- [ ] 7. ConnectedAppsDialog P3s (depends on 4) — load sequencing, reset of
  `target`/`revokeError` on close, `scopeLabel` from the shared service. — DoD:
  the three P3s each have a failing-then-passing test.
- [ ] 8. PRIVACY.md (depends on 5) — "Connected MCP apps" row, "Connected apps
  (MCP)" section, account-deletion sentence, heading per owner answer. — DoD:
  every sentence in `consentCopy.ts` occurs in the section; no other section
  changes meaning.
- [ ] 9. Docs (depends on 6) — replace "The consent page does not exist yet" in
  `docs/mcp-oauth-request-fence.md:183-187` with how the page handles each
  outcome. — DoD: doc names the view and the outcome mapping.
- [ ] 10. Owner copy review — open the PR as draft; request owner review of the
  copy and an independent review of the proposal and PR via `claude-review.yml`.
  — DoD: owner approval of the copy recorded on the PR; no unaddressed P1/P2.

## Tests

- [ ] T1. `client/src/services/__tests__/oauthConsent.test.ts`: `scopeLabel` for
  both scopes, unknown, `constructor`, `toString`, `__proto__`; `parseConsentQuery`
  keeps `raw` identical (including `+`, `%20`, ordering); `submitConsent` maps
  200 code, 200 `access_denied`, 200 back to `/oauth/consent`, 200
  `server_error`, 503 `temporarily_unavailable`, 401, 400, network error,
  `javascript:` URL, missing `url`; body is exactly `{ accept, oauth_query }`.
- [ ] T2. `client/src/views/__tests__/OAuthConsentView.test.ts`: renders client
  name, id, scopes and every copy constant; `offline_access` sentence only when
  requested; Allow absent for unknown scope; double click sends one request;
  `consent-again` replaces the route and submits nothing; `server-error` shows the
  return link and does not navigate; `retry` re-enables; `signed-out` shows sign-in
  with the consent return path; `invalid` shows no actions; `pageshow` persisted
  resets pending; client name rendered as text (`<img onerror>` name stays text).
- [ ] T3. `ConnectedAppsDialog.test.ts`: overlapping loads apply only the newest;
  closing clears the target; `toString` scope shows "Other access".
- [ ] T4. `tests/spa.test.mjs` / `tests/security-headers.test.mjs`: flag off,
  `/oauth/consent` 404 and every existing path unchanged; flag on, 200,
  `X-Robots-Tag: noindex, follow`, robots meta, own canonical, CSP containing
  `frame-ancestors 'none'` and `form-action 'self'`, `X-Frame-Options: DENY`;
  sitemap has no `/oauth`.
- [ ] T5. `tests/account-connections.test.mjs`: client-name route field set,
  401, 404 unknown/disabled, same-origin required, not mounted flag off.
- [ ] T6. Synthetic end-to-end consent (server, flag on, synthetic client and
  learner as in `tests/academy-mcp-auth-provider.test.mjs`): authorize ->
  `/oauth/consent` served 200 -> client-name route -> POST consent through the
  same request shape `submitConsent` sends -> code -> token; and deny ->
  `error=access_denied`. Runs in `npm run test:server`.
- [ ] T7. `e2e/consent.spec.ts` (client-only, mocked `/api/*`, added to
  `playwright.client.config.ts`): keyboard-only flow (Tab reaches Deny then Allow,
  Enter activates), roles and accessible names, alert announced on error,
  `consent-again` and `server-error` paths; axe scan if the owner approves the
  dev dependency.
- [ ] T8. Copy parity test: each `consentCopy.ts` sentence occurs in PRIVACY.md's
  "Connected MCP apps" section.
- [ ] T9. Log and analytics test: a failing consent POST logs path and code only
  (no query, no URL); the page-view call for `oauth-consent` carries no query.
- [ ] T10. Full existing suites stay green: `npm test`, `npm run test:server`,
  `npm run test:e2e:client`, lint and typecheck.

## Rollback

Code-only change behind `ACADEMY_MCP_AUTH`, which stays off: revert the merge
commit. No migration, no data, no flag or deployment change to undo. With the
flag off the route, the client-name route and the connections router are not
served, so a revert has no learner-visible effect beyond the PRIVACY.md text and
the ConnectedAppsDialog fixes (the dialog is itself hidden with the flag off).

## Amendment 2026-12-02 (independent review)

- [ ] 11. `/login` route per design.md amendment item 1 (depends on 1). — DoD: a synthetic
  end-to-end test "signed out -> /login -> sign-in -> /oauth/consent -> allow -> code" passes;
  the page is noindex and flag-gated (flag off: not found, as today); a test rejects any
  return target other than the provider authorize URL with a signed query (no open redirect).
- [ ] 12. Fence refusal outcomes on the page per design.md amendment item 2 (depends on 6).
  — DoD: one test per refusal class, reusing the `tests/oauth-fence.test.mjs` cases; "Allow"
  is not offered a second time after a refusal.
- [ ] 13. Client-name source per design.md amendment item 3 (depends on 3). — DoD: a test pins
  the returned field set and that no audit `metadata` is present.
