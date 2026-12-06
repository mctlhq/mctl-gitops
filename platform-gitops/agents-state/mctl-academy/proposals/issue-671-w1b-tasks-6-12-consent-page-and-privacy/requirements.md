# W1b tasks 6 and 12: consent page and privacy copy for the personal MCP grant

## Context

The OAuth provider for the personal MCP endpoint (`/mcp/me`) is wired behind
`ACADEMY_MCP_AUTH` (main at `b6d28de209fdd5dac9c97779b6e2e2c63612d13c`). It sends
every learner who must approve a grant to `consentPage: "/oauth/consent"`
(`server/academy/mcp-auth.mjs:52`), but that page does not exist: the client
router has no such route (`client/src/router/index.ts:17-38`), and
`/oauth/consent` is not in `STATIC_SPA_PATHS` (`client/src/seo/spaRoutes.mjs:10-17`),
so the server answers it with 404 (`server/spa.mjs:59-72`). The request-fence
documentation says so explicitly: "The consent page does not exist yet. It must
block double submission, and handle both answers of a refused submission"
(`docs/mcp-oauth-request-fence.md:183-187`). `PRIVACY.md` lists no row for
connected MCP apps, no third-party host disclosure and no revocation path; the
accepted #637 plan made that a precondition of issuing any grant (#637
design.md "Privacy preconditions").

This proposal covers W1b task 6 (a Vue consent page) and task 12 (PRIVACY.md
and the consent copy), plus the three P3 defects carried from #656 in
`client/src/components/ConnectedAppsDialog.vue`. It changes no flag, no
migration, no OAuth client and no deployment. Both flags stay off everywhere,
and every test uses synthetic data.

## User stories

- AS a learner whose MCP host asks to read my progress I WANT a page that says
  exactly which app asks, what it will read, what it will never read, how long
  it stays connected and how to disconnect SO THAT my consent is informed.
- AS a learner I WANT to deny the request as easily as I allow it SO THAT
  saying no costs nothing.
- AS a keyboard or screen-reader user I WANT the page operable without a mouse
  and announced correctly SO THAT I can decide unaided.
- AS a learner reading PRIVACY.md I WANT the MCP-app data, its retention, its
  deletion and the host disclosure stated SO THAT the policy matches the
  product.
- AS the owner I WANT the copy on the page and in PRIVACY.md to come from one
  reviewed text SO THAT they cannot drift.
- AS an operator I WANT the page to cooperate with the request fence (#661/#663)
  SO THAT a stale, reloaded or double-submitted page never mints an unexpected
  grant beyond the accepted residual risks D1-D3.

## Acceptance criteria (EARS)

Routing, SEO and headers

- WHILE `ACADEMY_MCP_AUTH` is not exactly `on` THE SYSTEM SHALL answer
  `GET /oauth/consent` exactly as today (404 with `noindex`), and every existing
  route, status code, head tag and the sitemap SHALL be unchanged.
- WHILE `ACADEMY_MCP_AUTH` is `on` THE SYSTEM SHALL answer `GET /oauth/consent`
  with 200, the SPA shell, `X-Robots-Tag: noindex, follow`, a robots meta of
  `noindex, follow` and its own canonical.
- THE SYSTEM SHALL keep the Content-Security-Policy byte-identical, including
  `frame-ancestors 'none'` and `form-action 'self'`, and keep
  `X-Frame-Options: DENY` on the consent page.
- THE SYSTEM SHALL NOT list `/oauth/consent` in `client/public/sitemap.xml`.

Content of the page

- WHEN the page renders a valid request THE SYSTEM SHALL show the client's
  registered name (or "Unnamed app <client id>" when it has none), its client
  id, and one line per requested scope with a plain-language label and the raw
  scope string.
- THE SYSTEM SHALL state that the app can read only progress counts (attempted,
  correct, unseen, accuracy, per domain, for one course at a time, server-recorded
  attempts only), and that it cannot read answers, question text, e-mail, name,
  or any account identifier.
- THE SYSTEM SHALL state that progress returned to the app leaves Academy and is
  then governed by the app's own terms, and may be passed to the app's model
  provider.
- WHEN `offline_access` is requested THE SYSTEM SHALL state that the app stays
  connected after the learner signs out of the website, up to 30 days without use,
  and that signing out does not disconnect it.
- THE SYSTEM SHALL state that the learner can disconnect at any time under
  "Connected apps" in the account menu, and that deleting the account removes
  every connection immediately.
- IF the request contains a scope that is not in `MCP_AUTH_INVARIANTS.scopes`
  THEN THE SYSTEM SHALL show it as "Other access" with the raw string and SHALL
  NOT offer the Allow action.
- THE SYSTEM SHALL render all server- and query-derived strings (client name,
  client id, scopes) through text interpolation only, never as HTML.
- WHEN a scope label is looked up THE SYSTEM SHALL use own-property lookup
  (`Object.hasOwn`), so a scope such as `constructor` or `toString` resolves to
  "Other access".

Decision and the request fence

- WHEN the learner activates Allow THE SYSTEM SHALL send exactly one
  `POST /api/auth/oauth2/consent` with `{ accept: true, oauth_query }`, where
  `oauth_query` is the page's own query string forwarded byte-for-byte, and SHALL
  NOT reconstruct, reorder, or re-encode it, and SHALL send no client-side
  generation, counter, or timestamp.
- WHEN the learner activates Deny THE SYSTEM SHALL send exactly one
  `POST /api/auth/oauth2/consent` with `{ accept: false, oauth_query }`.
- WHILE a decision request is in flight THE SYSTEM SHALL disable both actions
  and ignore further activations, so one page instance sends at most one decision
  at a time.
- WHEN the answer carries a target URL that is the client's redirect URI with a
  `code` or `error=access_denied` THE SYSTEM SHALL navigate the top window to it,
  after checking that its scheme is `http:` or `https:`.
- WHEN the answer's target URL is `/oauth/consent` on Academy's own origin (the
  fence refused a stale write) THE SYSTEM SHALL replace the current page with
  that URL, reset its state, and show "This request changed while the page was
  open. Review it again." without submitting anything.
- WHEN the answer's target URL carries `error=server_error` THE SYSTEM SHALL show
  that Academy could not complete the connection and offer a "Return to <app>"
  link to that URL, without navigating automatically.
- IF the answer is 503 `temporarily_unavailable` (`server/auth.mjs:433-435`) or a
  network failure THEN THE SYSTEM SHALL show a retryable error and re-enable the
  actions.
- IF the answer is 401 THEN THE SYSTEM SHALL show a sign-in prompt using the
  existing sign-in buttons whose return path is the current consent URL
  (`safeReturnPath`), and SHALL NOT submit a decision.
- IF the answer is any other 4xx, or the page has no `client_id`/`scope` in its
  query THEN THE SYSTEM SHALL show "This request is no longer valid. Return to
  your app and start again." with no Allow or Deny action.
- WHEN the page is restored from the back-forward cache THE SYSTEM SHALL reset
  the in-flight state so the actions are not stuck disabled.

Accessibility

- THE SYSTEM SHALL give the page exactly one `h1`, place Deny and Allow as native
  buttons reachable by Tab in that order, with Deny not styled as secondary to
  the point of being hidden, and with no default-focused Allow.
- WHEN a status or error message appears THE SYSTEM SHALL announce it through a
  `role="status"` or `role="alert"` region.
- THE SYSTEM SHALL use only existing `@mctlhq/ui` components and Vue; no new
  runtime dependency.

Connected apps dialog (carried P3s from #656)

- WHEN two loads of the connections list overlap THE SYSTEM SHALL apply only the
  answer of the newest load.
- WHEN the Connected apps dialog closes THE SYSTEM SHALL clear the pending
  disconnect target and its error, so the confirmation does not reappear on the
  next open.
- THE SYSTEM SHALL resolve scope labels in the dialog through the same shared,
  own-property label function the consent page uses.

Privacy copy

- THE SYSTEM SHALL add to `PRIVACY.md` a "Connected MCP apps" row (client name,
  scopes, resource, consent time, token hashes; kept until revoked, expired with
  refresh at most 30 days, or account deletion; backups about 14 days), the
  third-party host disclosure, per-client explicit revocable consent, that
  sign-out does not disconnect, that account deletion removes every grant
  immediately, that no e-mail, name, answers or tokens are sent to apps or
  written to logs, and that tokens are not used to call any other service.
- THE SYSTEM SHALL keep the consent page's disclosure sentences and the
  PRIVACY.md section consistent, enforced by a test that compares them.
- WHILE the owner has not reviewed and approved the copy THE SYSTEM SHALL keep
  the PR in draft or unmerged.

Logging

- THE SYSTEM SHALL NOT log the consent query string, the client's redirect URI,
  any code, token or answer; error logging stays path-plus-code only
  (`server/middleware/request-log.mjs:8-13`).

## Out of scope

- Turning on `ACADEMY_MCP` or `ACADEMY_MCP_AUTH` anywhere; any deploy, release,
  migration, real OAuth client, real account or marketplace submission.
- The `/login` page that `loginPage: "/login"` (`server/academy/mcp-auth.mjs:51`)
  points to; it does not exist in the client either (recorded under Open
  questions as a separate pilot blocker).
- Per-host legal review of the disclosure under LEGAL.md (G1b-issue).
- Narrowing scopes on the page (partial approval); the learner allows all or
  nothing.
- Closing the accepted residual risks D1-D3 of
  `docs/mcp-oauth-request-fence.md:166-181`.
- PR #667 and PR #668.

## Open questions

- The owner must review the exact copy (design.md "Consent copy"); this
  proposal records a draft only.
- How the page learns the client's name: the design adds a small Academy route
  (`GET /api/account/connections/client/:clientId`). Whether
  `@better-auth/oauth-provider@1.7.29` exposes a usable public-client endpoint
  instead could not be checked: `node_modules` is absent in this clone.
- The exact name of the signed-query expiry parameter in 1.7.29 was not
  verifiable here; the design treats expiry as server-authoritative.
- Whether PRIVACY.md should carry the section as "not yet available" until
  G1b-issue, or only be merged together with G1b-issue.
- Whether to add `@axe-core/playwright` as a dev dependency for automated a11y
  checks, or keep to role, name and keyboard assertions with the existing tools.
- `/login` (the provider's `loginPage`) does not exist; without it a signed-out
  learner cannot reach consent through the provider's normal flow. This needs its
  own task before any pilot.
- Issue #666 could not be read from this run (no GitHub access); nothing in
  this proposal depends on it beyond what main and the fence doc state.

## Amendment 2026-12-02

The open question "`/login` does not exist" is resolved by adding `/login` to this slice
(design.md amendment item 1, task 11). The open question on the provider's public-client
endpoint is answered: `/oauth2/public-client` and `/oauth2/public-client-prelogin` exist in
1.7.29 (design.md amendment item 3). No real client, account, release or flag change is
authorized by this proposal.
