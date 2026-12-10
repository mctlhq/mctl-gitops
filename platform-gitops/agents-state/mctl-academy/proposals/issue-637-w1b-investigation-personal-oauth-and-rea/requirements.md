# W1b / G1b investigation: personal OAuth and read-only progress for the Academy MCP adapter

## Context

Issue mctlhq/mctl-academy#637 (part of epic #634) asks for an investigation and a
proposal for W1b / G1b of the accepted #634 plan: the gates a personal,
OAuth-protected, read-only progress surface on the Academy MCP adapter would have
to pass. W1a (#635) is merged: `server/academy/mcp.mjs` serves two anonymous tools
(`academy_catalog`, `academy_course`) only when `ACADEMY_MCP=on`. The adapter
refuses any `Authorization` or `Cookie` header, and the flag is off in every
deployed environment. The issue authorizes research and a proposal only. It does
not authorize implementation, dependency changes, Portal or ZITADEL
configuration, token issuance, enabling `ACADEMY_MCP`, deploys or GitOps changes.

The binding gates are the W1b sections of the #634 proposal (requirements.md
"W1b / G1b", design.md "W1b - personal progress and AS selection"). This proposal
gives a verdict for each Authorization Server (AS) option, based on evidence
gathered on 2026-11-29:

- **Option A: better-auth OAuth provider (`@better-auth/oauth-provider` 1.7.29), embedded in Academy.** CONDITIONAL GO. It is the only candidate allowed into a synthetic-proof implementation slice, and token issuance stays off in every deployed environment.
- **Option B1: MCTL ZITADEL as the AS for the Academy MCP resource.** NO-GO. ZITADEL has no RFC 8707 resource indicators (zitadel/zitadel#12710 open). It has an open audience-restriction gap (#10139). It has no CIMD and no DCR (#9810 open). It also covers only learners who signed in with ZITADEL.
- **Option B2: the MCTL Cloudflare MCP Portal (`mcp.mctl.ai`, mctlhq/.github#35/#44).** NO-GO as an AS. The Portal is an OAuth client and aggregator in front of upstreams that each run their own AS. It is private and gated by Cloudflare Access, and its epic has been paused since 2026-10-12. Choosing it still requires an upstream AS, which leads back to Option A.

The proposal then defines the smallest bounded implementation slice that would
follow if the owner approves (W1b-impl). That slice adds one personal read-only
tool behind a second flag, plus the synthetic proof plan it must pass.

## User stories

- AS the Academy owner I WANT a per-option GO / NO-GO verdict backed by upstream evidence SO THAT I can decide G1b without assuming any AS is acceptable.
- AS a signed-in learner I WANT to let an MCP host I choose read my own Academy progress, read-only, after an explicit consent SO THAT I can study with an assistant without exporting my data by hand.
- AS a learner I WANT to revoke that access, or delete my account, and have the next request with any token fail SO THAT revocation is real and does not wait for a TTL.
- AS a guest or anonymous MCP client I WANT the catalog tools to keep working exactly as in W1a SO THAT personal tools never change the anonymous contract.
- AS a reviewer I WANT a synthetic proof plan with negative tests (wrong, expired, foreign, revoked and refreshed-away tokens, unknown user, IDOR) SO THAT the slice can be judged on evidence rather than claims.

## Acceptance criteria (EARS)

Investigation deliverable (this proposal):

- THE PROPOSAL SHALL state a GO, CONDITIONAL GO or NO-GO verdict for each AS option (A, B1, B2), each backed by an upstream link or a repository observation, as recorded in design.md "AS verdicts".
- THE PROPOSAL SHALL pin the MCP authorization spec revision, the MCP SDK version and the AS library version, with official links, and SHALL record where the pinned SDK does not support a revision the platform prefers.
- IF neither AS option satisfies every gate in the synthetic proof THEN THE SYSTEM SHALL keep personal tools disabled, and the verdict SHALL become NO-GO without a fallback mechanism.

Implementation slice W1b-impl (only if separately approved):

- WHILE `ACADEMY_MCP_AUTH` is not exactly `on` THE SYSTEM SHALL behave byte-for-byte as W1a for every route, including `/mcp`, `/mcp/me`, `/.well-known/oauth-protected-resource*` and `/.well-known/oauth-authorization-server*`. It SHALL issue no tokens, register no OAuth provider plugin endpoints and add no new startup dependency.
- WHILE `ACADEMY_MCP_AUTH=on` is set without `ACADEMY_MCP=on` THE SYSTEM SHALL refuse to boot.
- WHILE the anonymous endpoint `/mcp` is served THE SYSTEM SHALL keep refusing `Authorization` and `Cookie` headers and SHALL list only `academy_catalog` and `academy_course`.
- WHEN a request reaches the authenticated endpoint `/mcp/me` without a bearer token THE SYSTEM SHALL answer 401 with `WWW-Authenticate: Bearer resource_metadata="<PRM URL>"`. It SHALL NOT list or call any tool.
- WHEN a client fetches the Protected Resource Metadata (RFC 9728) for `/mcp/me` THE SYSTEM SHALL return the canonical resource URI, exactly one authorization server (Academy's own issuer), `bearer_methods_supported: ["header"]` and the supported scope `academy:progress.read`.
- WHEN an authorization request lacks PKCE, uses a method other than S256, lacks a `resource` parameter, or names a resource other than the canonical `/mcp/me` URI THE SYSTEM SHALL refuse it, and SHALL refuse the token request in the same way.
- WHEN an authorization request names a `client_id` that is not pre-registered, is disabled, or uses a `redirect_uri` that does not match exactly THE SYSTEM SHALL refuse it. Dynamic Client Registration and CIMD SHALL be disabled.
- WHEN `/mcp/me` receives a bearer token THE SYSTEM SHALL accept it only if one database lookup in the same request shows all of these: the token exists as an opaque access token, it was issued by this issuer, it is not revoked, it is not expired, its resources include exactly the canonical `/mcp/me` URI, its scopes include `academy:progress.read`, its client is registered and enabled, the consent for (user, client) still exists, and the user row exists. Otherwise the request SHALL get 401 `invalid_token`, or 403 `insufficient_scope` for a scope failure.
- WHEN a learner revokes a connected app, or a refresh token is rotated, or an access or refresh token is revoked through `/oauth2/revoke` THE SYSTEM SHALL reject the affected tokens on their next use, whatever their remaining TTL.
- WHEN an already-rotated refresh token is presented again outside the plugin's replay grace THE SYSTEM SHALL reject it.
- WHEN a learner deletes their account (`DELETE /api/account`) THE SYSTEM SHALL delete every OAuth consent, access token and refresh token of that user in the same statement cascade. The next use of any of them SHALL get 401, and the deletion SHALL never fail because of an OAuth row.
- THE SYSTEM SHALL derive the learner identity only from the token row's `userId` (the better-auth `user.id`). No tool SHALL accept a `userId`, e-mail or account argument. No e-mail matching or implicit account linking SHALL be added, `refuseZitadelCrossLink` SHALL keep its behaviour, and cookies SHALL never authenticate an MCP request.
- THE SYSTEM SHALL never forward an MCP bearer token, or any GitHub, Google or ZITADEL token, to another service, and SHALL never log a token value.
- WHEN `academy_get_progress({courseId})` is called with a valid token THE SYSTEM SHALL return `calculateProgressStats` from `shared/progress.mjs`. The inputs SHALL be the eligible bundle for that course (the same internal artefact `server/academy/catalog.mjs` validates) and the caller's full server attempt log, ordered by `(attempted_at ASC, id ASC)`. The output SHALL be labelled as covering server-recorded attempts only.
- WHILE two server attempts for one question share the same `attempted_at` THE SYSTEM SHALL select the same row in `GET /api/attempts` and in `academy_get_progress`, using the tie-break `id`.
- IF an attempt references a question that is not in the eligible bundle (retired, quarantined or unknown) THEN THE SYSTEM SHALL exclude it from every count, exactly as the web projection does, and SHALL NOT alter or delete the attempt row.
- IF `courseId` is unknown THEN THE SYSTEM SHALL return the typed `not_found` error. A user without attempts SHALL get zero counts, not an error. No input SHALL let one learner observe another learner's data.
- THE SYSTEM SHALL keep token issuance off in every deployed environment until a separate owner decision (G1b-issue) after PRIVACY.md, consent copy, retention and host disclosure are merged.

## Out of scope

- Any runtime code, dependency change, migration, Portal or ZITADEL configuration change, client registration, token issuance, flag enablement, deploy or GitOps change in this step (issue #637 scope).
- In W1b-impl: `academy_dashboard`, `academy_review_mistakes` and `academy_recommend`. Each is a later slice that reuses the same verifier.
- Any write over MCP (W2/G2), UI resources or `_meta.ui` (W3/G3), mock exams (W4), host pilots and external publication (W6/G6, W7/G7), and Portal registration of Academy as an upstream.
- DCR (RFC 7591) and CIMD client registration. Both are disabled in W1b-impl. CIMD may be a later, separately reviewed change.
- Changes to `GET/POST/DELETE /api/attempts` semantics other than the deterministic tie-break, and any change to guest, offline or sync logic in `client/src/services/progressStore.ts`.
- Changes to CONTENT-POLICY.md, SOURCES.md, LEGAL.md or evidence CI.

## Open questions

- Protocol revision: the platform prefers MCP `2026-07-28` (mctlhq/.github#44). No published TypeScript SDK supports it yet: `@modelcontextprotocol/sdk` 1.32.2 and `@modelcontextprotocol/core` 2.4.0 both have `LATEST_PROTOCOL_VERSION = "2025-11-25"`. This proposal pins transport at `2025-11-25` and requires the authorization behaviour to satisfy both the `2025-11-25` and `2026-07-28` authorization texts. Should a later `2026-07-28` SDK release block issuance, or only Portal distribution?
- ZITADEL deployment facts were not observable. This run could not see the deployed ZITADEL version or whether `ZITADEL_*` is set for production Academy: the gitops `values.yaml` lists no `ZITADEL_*` ExternalSecret keys, but Vault contents were not read. The B1 verdict does not depend on this, because it rests on missing upstream features.
- `@better-auth/oauth-provider` 1.7.29 requires `better-auth ^1.7.29`, and Academy pins `^1.7.15` (bun.lock 1.7.15). The bump touches every existing sign-in path. Should it be its own preparatory PR (the proposal assumes yes, task 1)?
- The plugin's `oauthAccessToken.userId` and `oauthRefreshToken.userId` references declare no `onDelete`. W1b-impl writes its own migration with explicit `ON DELETE CASCADE`, so account deletion cannot regress. The plugin's own default was not verified.
- Token lifetimes: the proposal assumes access 15 min, refresh 30 days, rotation on every use. These are owner policy values, and revocation does not depend on them.
- Canonical resource URI: the proposal assumes `https://academy.mctl.ai/mcp/me`. A path separate from the anonymous `/mcp` keeps discovery and exposure separate. A single endpoint with a conditional tool list was rejected (design.md, Alternatives).
- Which MCP hosts, if any, would be pre-registered at G1b-issue is an owner and LEGAL decision. No host is assumed.
